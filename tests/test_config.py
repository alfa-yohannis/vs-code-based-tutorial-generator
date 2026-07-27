import unittest

from autotutorial.config import VOICES, Step, resolve_voice, voice_language


class ResolveVoiceTest(unittest.TestCase):
    def test_alias_maps_to_edge_id(self):
        self.assertEqual(resolve_voice("ardi"), "id-ID-ArdiNeural")
        self.assertEqual(resolve_voice("gadis"), "id-ID-GadisNeural")
        self.assertEqual(resolve_voice("andrew"), "en-US-AndrewNeural")

    def test_alias_is_case_insensitive(self):
        self.assertEqual(resolve_voice("Ardi"), "id-ID-ArdiNeural")
        self.assertEqual(resolve_voice("ARDI"), "id-ID-ArdiNeural")

    def test_full_voice_id_passes_through(self):
        self.assertEqual(resolve_voice("en-GB-RyanNeural"), "en-GB-RyanNeural")
        # an unknown alias is treated as a literal voice id, unchanged
        self.assertEqual(resolve_voice("id-ID-ArdiNeural"), "id-ID-ArdiNeural")

    def test_ardi_is_registered(self):
        self.assertEqual(VOICES["ardi"], "id-ID-ArdiNeural")


class VoiceLanguageTest(unittest.TestCase):
    def test_indonesian_voices(self):
        self.assertEqual(voice_language("ardi"), "Indonesian")
        self.assertEqual(voice_language("gadis"), "Indonesian")
        self.assertEqual(voice_language("id-ID-ArdiNeural"), "Indonesian")

    def test_english_voices(self):
        self.assertEqual(voice_language("andrew"), "English")
        self.assertEqual(voice_language("en-GB-RyanNeural"), "English")

    def test_unknown_locale_defaults_to_english(self):
        self.assertEqual(voice_language("bogus"), "English")


class StepTest(unittest.TestCase):
    def test_defaults(self):
        s = Step("say", say="hi")
        self.assertEqual(s.kind, "say")
        self.assertEqual(s.code, "")
        self.assertEqual(s.cmd, "")


if __name__ == "__main__":
    unittest.main()
