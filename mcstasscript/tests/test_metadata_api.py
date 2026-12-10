import io
import os
import unittest
import unittest.mock

from mcstasscript.interface.instr import McStas_instr
from mcstasscript.helper.mcstas_objects import MetadataBlock
from mcstasscript.tests.helpers_for_tests import WorkInTestDir


def _make_instr():
    THIS_DIR = os.path.dirname(os.path.abspath(__file__))
    dummy_path = os.path.join(THIS_DIR, "dummy_mcstas")
    with WorkInTestDir():
        instr = McStas_instr("TestInstr",
                             package_path=dummy_path,
                             checks=False)
    instr.add_component("Origin", "test_for_reading")
    instr.add_component("Sample", "test_for_reading")
    return instr


class TestInstrMetadataAPI(unittest.TestCase):

    def setUp(self):
        self.instr = _make_instr()
        origin = self.instr.get_component("Origin")
        origin.add_METADATA("stored", "txt", "some text")
        origin.add_METADATA("info", "JSON", '{"a": 1}')
        sample = self.instr.get_component("Sample")
        sample.add_METADATA("note", "txt", "hello")

    def test_get_METADATA_all(self):
        result = self.instr.get_component_METADATA()
        self.assertEqual(result, {
            "Origin": {
                "stored": {"type": "txt", "value": "some text"},
                "info": {"type": "JSON", "value": '{"a": 1}'},
            },
            "Sample": {
                "note": {"type": "txt", "value": "hello"},
            },
        })

    def test_get_METADATA_component(self):
        result = self.instr.get_component_METADATA("Origin")
        self.assertEqual(result, {
            "Origin": {
                "stored": {"type": "txt", "value": "some text"},
                "info": {"type": "JSON", "value": '{"a": 1}'},
            },
        })

    def test_get_METADATA_specific_block(self):
        result = self.instr.get_component_METADATA("Origin", "stored")
        self.assertEqual(result, {
            "Origin": {
                "stored": {"type": "txt", "value": "some text"},
            },
        })

    def test_get_METADATA_specific_block_json(self):
        result = self.instr.get_component_METADATA("Origin", "info")
        self.assertEqual(result["Origin"]["info"]["type"], "JSON")
        self.assertEqual(result["Origin"]["info"]["value"], '{"a": 1}')

    def test_get_METADATA_component_not_found(self):
        with self.assertRaises(NameError):
            self.instr.get_component_METADATA("Nonexistent")

    def test_get_METADATA_name_not_found(self):
        with self.assertRaises(KeyError):
            self.instr.get_component_METADATA("Origin", "nonexistent")

    def test_get_METADATA_name_without_component(self):
        with self.assertRaises(ValueError):
            self.instr.get_component_METADATA(metadata_name="stored")

    @unittest.mock.patch("sys.stdout", new_callable=io.StringIO)
    def test_show_METADATA(self, mock_stdout):
        self.instr.show_METADATA()
        output = mock_stdout.getvalue()
        self.assertIn("Origin:", output)
        self.assertIn("stored (txt, component-user):", output)
        self.assertIn("  some text", output)
        self.assertIn("info (JSON, component-user):", output)
        self.assertIn("Sample:", output)

    def test_show_METADATA_empty(self):
        instr = _make_instr()
        with unittest.mock.patch("sys.stdout", new_callable=io.StringIO) as output:
            instr.show_METADATA()
        self.assertEqual(output.getvalue(), "No METADATA blocks defined.\n")

    def test_metadata_type(self):
        self.assertEqual(self.instr.get_component("Origin").metadata_type("stored"), "txt")
        self.assertEqual(self.instr.get_component("Sample").metadata_type("note"), "txt")

    def test_metadata_data(self):
        self.assertEqual(self.instr.get_component("Origin").metadata_data("stored"),
                         "some text")
        self.assertEqual(self.instr.get_component("Sample").metadata_data("note"),
                         "hello")

    def test_metadata_type_not_found(self):
        with self.assertRaises(KeyError):
            self.instr.get_component("Origin").metadata_type("nonexistent")

    def test_metadata_data_not_found(self):
        with self.assertRaises(NameError):
            self.instr.get_component("Nonexistent").metadata_data("stored")

    def test_instrument_metadata_is_independent_of_component_metadata(self):
        self.instr.add_METADATA("stored", "JSON", '{"instrument": true}')
        block = self.instr.get_METADATA("stored")
        self.assertEqual((block.source, block.type, block.value),
                         ("instrument", "JSON", '{"instrument": true}'))
        self.assertEqual(self.instr.metadata_type("stored"), "JSON")
        self.assertEqual(self.instr.metadata_data("stored"), '{"instrument": true}')
        self.assertEqual(self.instr.get_component_METADATA("Origin", "stored")
                         ["Origin"]["stored"]["value"], "some text")
        self.instr.remove_METADATA("stored")
        self.assertIsNone(self.instr.get_METADATA("stored"))
        self.assertEqual(self.instr.get_component("Origin").metadata_data("stored"),
                         "some text")

    def test_component_query_returns_effective_override(self):
        origin = self.instr.get_component("Origin")
        origin.metadata_list.insert(
            0, MetadataBlock("stored", "old", "default", source="component-defined"))
        expected = {"type": "txt", "value": "some text"}
        self.assertEqual(self.instr.get_component_METADATA()["Origin"]["stored"],
                         expected)
        self.assertEqual(self.instr.get_component_METADATA("Origin", "stored")
                         ["Origin"]["stored"], expected)
        origin.remove_METADATA("stored")
        self.assertEqual(self.instr.get_component_METADATA("Origin", "stored")
                         ["Origin"]["stored"], {"type": "old", "value": "default"})

    def test_show_metadata_labels_owners_and_sources(self):
        self.instr.add_METADATA("title", "txt", "instrument text\nsecond line")
        with unittest.mock.patch("sys.stdout", new_callable=io.StringIO) as output:
            self.instr.show_METADATA()
        text = output.getvalue()
        self.assertIn("Instrument TestInstr:\n  title (txt, instrument):\n"
                      "    instrument text\n    second line\n", text)
        self.assertIn("Component Origin:\n  stored (txt, component-user):\n"
                      "    some text\n", text)

    def test_instrument_metadata_header_order(self):
        self.instr.add_METADATA("first", "txt", "one")
        self.instr.add_METADATA("second", "JSON", "{}")
        for component in self.instr.component_list:
            component.gauss = 0
            component.test_string = '"test"'
        output = unittest.mock.mock_open()
        with unittest.mock.patch("builtins.open", output):
            self.instr.write_full_instrument()
        text = "".join(call.args[0] for call in output().write.call_args_list)
        self.assertLess(text.index("DEFINE INSTRUMENT TestInstr"),
                        text.index("METADATA txt first %{"))
        self.assertLess(text.index("METADATA txt first %{"),
                        text.index("METADATA JSON second %{"))
        self.assertLess(text.index("METADATA JSON second %{"), text.index("DECLARE \n"))
        self.assertLess(text.index("DECLARE \n"), text.index("COMPONENT Origin"))


if __name__ == "__main__":
    unittest.main()
