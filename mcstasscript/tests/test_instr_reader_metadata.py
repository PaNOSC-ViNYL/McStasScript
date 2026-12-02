import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mcstasscript.helper.mcstas_objects import Component, MetadataBlock
from mcstasscript.instr_reader.control import InstrumentReader


class FakeInstrument:
    def __init__(self, name):
        self.name = name
        self.metadata_list = []
        self.component_list = []

    def add_METADATA(self, name, type, value):
        self.metadata_list.append(MetadataBlock(name, type, value))

    def add_component(self, name, component_name):
        component = Component(name, component_name)
        object.__setattr__(component, "parameter_names", [])
        self.component_list.append(component)
        return component


class TestReaderMetadata(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "test.instr"
        self.path.write_text('''DEFINE INSTRUMENT Demo()
METADATA "application/json" "header-name" %{
{"url": "https://example.org", "quote": "\\\\""}
/* text, not a comment
TRACE
%}
TRACE
COMPONENT first = Arm()
AT (0, 0, 0) ABSOLUTE
METADATA "text/plain" "first-name" %{
line one
  "line two" \\\\ path

%}
METADATA txt other %{inline%}
COMPONENT second = Arm()
AT (0, 0, 0) ABSOLUTE
METADATA txt second %{another%}
END
''')

    def test_read_and_generate(self):
        instrument = FakeInstrument("test")
        InstrumentReader(str(self.path)).add_to_instr(instrument)
        header = instrument.metadata_list[0]
        self.assertEqual((header.name, header.type), ("header-name", "application/json"))
        self.assertEqual(header.value, '{"url": "https://example.org", "quote": "\\\\""}\n'
                                       '/* text, not a comment\nTRACE')
        first, second = instrument.component_list
        self.assertEqual(first.metadata_list[0].value, 'line one\n  "line two" \\\\ path\n')
        self.assertEqual(first.metadata_list[1].value, "inline")
        self.assertEqual(second.metadata_list[0].name, "second")

        output = Path(self.temp.name) / "generated.py"
        with patch("mcstasscript.instr_reader.control.McStas_instr", FakeInstrument):
            InstrumentReader(str(self.path)).generate_py_version(str(output))
        with patch("mcstasscript.interface.instr.McStas_instr", FakeInstrument):
            namespace = {}
            exec(compile(output.read_text(), str(output), "exec"), namespace)
        generated = namespace["Demo"]
        self.assertEqual(generated.metadata_list[0].value, header.value)
        self.assertEqual(generated.component_list[0].metadata_list[0].value,
                         first.metadata_list[0].value)
        self.assertEqual(generated.component_list[1].metadata_list[0].name, "second")

    def test_unterminated_metadata(self):
        self.path.write_text("DEFINE INSTRUMENT Demo()\nMETADATA txt x %{\nno end\n")
        with self.assertRaisesRegex(ValueError, "Unterminated METADATA"):
            InstrumentReader(str(self.path)).add_to_instr(FakeInstrument("test"))

    def test_escaped_header_tokens(self):
        self.path.write_text('DEFINE INSTRUMENT Demo()\n'
                             r'METADATA "text/\"quoted" "a\\b" %{x%}' + '\nEND\n')
        instrument = FakeInstrument("test")
        InstrumentReader(str(self.path)).add_to_instr(instrument)
        self.assertEqual(instrument.metadata_list[0].type, 'text/"quoted')
        self.assertEqual(instrument.metadata_list[0].name, 'a\\b')


if __name__ == "__main__":
    unittest.main()
