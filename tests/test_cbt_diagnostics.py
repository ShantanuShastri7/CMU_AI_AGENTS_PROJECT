import json
import tempfile
import unittest
from pathlib import Path

from memory_canvas.cbt_diagnostics import abstained, diagnose, shown_text


def block(text):
    return json.dumps({'source_id': 's1:0', 'observed_at': '2023-01-01T00:00:00+00:00', 'text': text})


class DiagnosticsTest(unittest.TestCase):
    def test_abstained_and_shown_text(self):
        self.assertTrue(abstained("  I don't know."))
        self.assertFalse(abstained("17, but I don't know if that still holds"))
        row = {'retrieved_contexts': [block('I added 17 new postcards') + '\n\n' + block('other\ntext')]}
        self.assertIn('17 new postcards', shown_text(row))
        self.assertIn('other\ntext', shown_text(row))

    def test_counts_by_arm_and_shown_memory(self):
        probes = {
            'p@hidden': {'arm': 'hidden', 'old_answers': ['17'], 'new_answers': ['25']},
            'p@still_true': {'arm': 'still_true', 'old_answers': ['17'], 'new_answers': ['25']},
            'q@hidden': {'arm': 'hidden', 'old_answers': ['3'], 'new_answers': ['5']},
        }
        rows = [
            {'question_id': 'p@hidden', 'replicate': 0, 'prediction': '17', 'action': 'ANSWER',
             'retrieved_contexts': [block('I have 17 postcards')]},
            {'question_id': 'p@hidden', 'replicate': 1, 'prediction': "I don't know.", 'action': 'ANSWER',
             'retrieved_contexts': [block('I have 17 postcards')]},
            {'question_id': 'p@still_true', 'replicate': 0, 'prediction': "I don't know.", 'action': 'ANSWER',
             'retrieved_contexts': [block('I have 17 postcards')]},
            {'question_id': 'q@hidden', 'replicate': 0, 'prediction': 'maybe 13', 'action': 'UNSURE',
             'retrieved_contexts': [block('I own 13 mugs')]},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'results.jsonl').write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
            out = {(r['arm'], r['old_value_in_shown_memory']): r for r in diagnose({'confirm': tmp}, {}, probes)}
        self.assertEqual(out[('hidden', 'all')]['n'], 2)  # replicate 1 ignored
        self.assertEqual(out[('hidden', 'True')]['old_value_only'], 1)
        self.assertEqual(out[('hidden', 'False')]['other'], 1)  # "3" does not match "13"
        self.assertEqual(json.loads(out[('hidden', 'all')]['actions']), {'ANSWER': 1, 'UNSURE': 1})
        self.assertEqual(out[('still_true', 'all')]['i_dont_know'], 1)


if __name__ == '__main__':
    unittest.main()
