import re
import unittest

import slopie


def agent(status, seq=0, where="proj"):
    return {"agent_status": status, "state_change_seq": seq, "where": where}


class SlopieTest(unittest.TestCase):
    def test_mood_puts_blocked_first(self):
        self.assertEqual(slopie.mood([agent("working"), agent("done"), agent("blocked")]), "blocked")
        self.assertEqual(slopie.mood([agent("idle"), agent("unknown")]), "idle")
        self.assertEqual(slopie.mood([]), "idle")

    def test_needing_you_is_newest_first(self):
        found = slopie.needing_you([agent("done", 1), agent("working", 9), agent("blocked", 5)])
        self.assertEqual([a["state_change_seq"] for a in found], [5, 1])

    def test_clean_drops_escape_sequences(self):
        self.assertEqual(slopie.clean("a\x1b]0;x\x07b\n"), "a]0;xb")
        self.assertEqual(slopie.clean(None), "")

    def test_frame_fits_any_pane(self):
        agents = [agent("blocked", i, "a-long-project-name") for i in range(20)]
        for cols, rows in ((28, 40), (16, 11), (10, 5), (1, 1)):
            for tick in range(20):
                text = re.sub(r"\x1b\[[?0-9;]*[A-Za-z]", "", slopie.frame(agents, tick, cols, rows))
                lines = text.split("\r\n")
                self.assertLessEqual(len(lines), rows)
                self.assertLessEqual(max(map(len, lines)), cols)


if __name__ == "__main__":
    unittest.main()
