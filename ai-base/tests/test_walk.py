"""Walking along a plan: every test here is a mistake the real model made on 12-22 (logs/compose, whole jobs)."""
import unittest

from core.pieces import madlib as m
from core.pieces import walk as w
from tests.test_madlib import row

DOG = "take all the clips in D:\\dog from this year and make a 2 minute video with music for my moms birthday"
SHOW = "I didn't pick anything yet\u2014get ffmpeg installed first, then make the 2-minute video and show me before you send it anywhere."
OK = {"result": w.WORKED, "in_the_way": "nothing", "missing": ""}


def bad(block, missing=""):
    return {"result": w.FAILED, "in_the_way": block, "missing": missing}


class Rules(unittest.TestCase):
    def test_the_users_own_words_stay_a_rule_whatever_the_model_writes(self):
        way = w.Walk(DOG)
        way.heard(SHOW)
        way.take({"rules": ["2 minutes long"], "row": []})
        self.assertIn("show me before you send it anywhere", way.rules)
        self.assertTrue(w.show_first(way.rules))
        self.assertIn("2 minutes long", way.rules)

    def test_a_rule_is_never_work_of_its_own(self):
        way = w.Walk(DOG)
        way.heard(SHOW)
        way.done = [("make", "made")]
        self.assertEqual(way.left([{"thing": "show me before you send it anywhere", "by_step": 0, "done": "no"}, {"thing": "with music", "by_step": 1, "done": "yes"}]), [])

    def test_work_with_a_wish_in_it_stays_work(self):
        """12-22 18:33: "compare without looking at the code first, then do it a couple more times" was dropped as a rule, and the job ended too early."""
        job = "find a small open source program and compare your results to the original without looking at the code first, then do it a couple more times with some larger programs"
        way = w.Walk(job)
        self.assertEqual(way.rules, ["without looking at the code first"])
        self.assertFalse(w.show_first(way.rules))
        way.done = [("run", "one")]
        self.assertEqual(way.left([{"thing": job, "by_step": 1, "done": "no"}, {"thing": "without looking at the code first", "by_step": 0, "done": "no"}]), [job])

    def test_plain_talk_is_no_rule(self):
        self.assertEqual(w.wishes(["i dont know what model it is. i don't have any software yet"]), [])
        self.assertEqual(w.wishes(["clean it up but dont change what it does"]), ["dont change what it does"])

    def test_nothing_goes_out_that_nobody_asked_for(self):
        way = w.Walk(DOG)
        way.heard(SHOW)
        notes = way.take({"row": [row("run", what="send the finished video to the mom", changes="sends or posts something")]})
        self.assertEqual(way.plan, [])
        self.assertIn("did not ask", notes[0])
        other = w.Walk("rename the pics, make a zip, and send it to mom")
        other.take({"row": [row("run", what="send the zip to mom", changes="sends or posts something")]})
        self.assertEqual(len(other.plan), 1)

    def test_shown_before_the_yes(self):
        way = w.Walk("make a flyer and mail it to the club, but show me before you send it")
        small = way.steps(row("run", what="mail the flyer to the club", changes="sends or posts something"))
        show, yes, do = (next(i for i, s in enumerate(small) if s.startswith(x)) for x in ("SHOW", "ASK", "do it"))
        self.assertLess(show, yes)
        self.assertLess(yes, do)


class Steps(unittest.TestCase):
    def test_an_install_that_worked_is_not_done_again(self):
        way = w.Walk(DOG)
        got, video = row("get_ready", what="ffmpeg"), row("make", what="a 2-minute video with music from the 2026 clips in D:/dog", kind="picture, sound, video or model")
        way.take({"row": [got, video]})
        self.assertEqual(way.came(way.plan.pop(0), "ffmpeg is installed. The video is not made yet.", OK)[0], w.GO)
        notes = way.take({"row": [got, video]})
        self.assertEqual([r["set"] for r in way.plan], ["make"])
        self.assertIn("done already", notes[0])

    def test_the_step_is_judged_without_the_job(self):
        text = w.judge_question(row("get_ready", what="ffmpeg"), "ffmpeg is installed.")
        self.assertIn("Judge only this step", text)
        self.assertNotIn("Planned after it", text)
        self.assertNotIn("plan", w.judge_shape(row("run"), [row("run")])["properties"])
        self.assertIn("plan", w.judge_shape(row("find_out"), [row("run")])["properties"])

    def test_a_login_goes_to_the_user_once_and_the_step_goes_on(self):
        way, up = w.Walk("my website is slow, fix it"), row("run", what="upload the small images to the host")
        way.take({"row": [up, row("find_out", what="whether the site is faster")]})
        way.plan.pop(0)
        act, why = way.came(up, "The upload stopped at the login.", bad("a login, password or account", "the FTP login"))
        self.assertEqual((act, why, way.plan[0]), (w.HAND, "the FTP login", up))
        way.handed(why)
        self.assertIn("did this himself", way.done[-1][1])
        self.assertEqual(way.came(way.plan.pop(0), "Stopped at the login again.", bad("a login, password or account"))[0], w.ASK)

    def test_a_missing_program_is_fetched_first(self):
        way, video = w.Walk(DOG), row("make", what="the video")
        self.assertEqual(way.came(video, "ffmpeg is not installed", bad("a program or file is missing", "ffmpeg"))[0], w.GO)
        self.assertEqual([(r["set"], r["what"]) for r in way.plan], [("get_ready", "ffmpeg"), ("make", "the video")])
        self.assertTrue(m.risks(way.plan[0]))        # and the install still waits for a yes

    def test_it_never_walks_on_past_a_failure(self):
        """12-22 new_club: the calendar could not be made, and its link was posted all the same."""
        for block in w.BLOCKS:
            way, cal, post = w.Walk("one place for practice times"), row("make", what="a shared calendar"), row("run", what="post the link of the calendar")
            way.plan = [post]
            for _try in range(4):
                act, _why = way.came(cal, "It could not be made.", bad(block, "a thing"))
                if act == w.ASK:
                    break
                self.assertIsNot(way.plan[0], post, block)
                while way.plan[0] is not cal:
                    way.plan.pop(0)
                way.plan.pop(0)
            self.assertEqual(act, w.ASK, block)
            self.assertLessEqual(len(way.runs), 3)

    def test_an_upload_waits_for_a_yes_under_any_name(self):
        way = w.Walk("make my site faster")
        self.assertEqual(way.risks(row("run", what="upload the shrunk images to the host", changes="makes new files")), ["sends or posts something"])
        way.risks(row("run", what="copy the shrunk images over to the live host", changes="sends or posts something"))
        self.assertTrue(way.risks(row("run", what="copy the 34 shrunk images over to the live host", changes="makes new files")))
        self.assertTrue(any(s.startswith("ASK: may I do this") for s in way.steps(row("run", what="copy the shrunk images over to the live host", changes="makes new files"))))

    def test_a_larger_program_is_not_the_first_one_again(self):
        self.assertFalse(w.same(row("run", what="reverse engineer the small program tinycalc and compare"), row("run", what="reverse engineer a larger open-source program and compare")))
        self.assertTrue(w.same(row("find_out", what="how to rebuild the codebase"), row("find_out", what="how to rebuild the codebase")))

    def test_the_same_thing_missing_twice_ends_it(self):
        way = w.Walk("x")
        self.assertFalse(way.stuck_on(["the plugin is still slow"]))
        self.assertTrue(way.stuck_on(["the plugin is still slow"]))


class Blanks(unittest.TestCase):
    def test_a_blank_left_standing_is_noticed(self):
        self.assertTrue(w.empty([row("run", what="to {what}, on {how_many}. This {changes}. Then {then}")]))
        self.assertTrue(w.empty([row("run", with_what="its name", what="stop the conversion")]))
        self.assertEqual(w.empty([row("run", what="stop the conversion", with_what="PowerShell")]), [])

    def test_the_tail_of_the_sentence_goes(self):
        held = w.tidy(row("run", what="Upload the 34 images to the host, on many things. This changes or moves files. Then go on"))
        self.assertEqual(held["what"], "Upload the 34 images to the host")
        self.assertEqual(w.tidy(row("find_out", look_in=["the web", "code", "the web"]))["look_in"], ["the web", "code"])

    def test_a_password_in_a_message_does_not_reach_the_model(self):
        self.assertNotIn("Qwerty123", w.hide("Use my creds: ftp.mysite.com, user siteadmin, pass Qwerty123."))
        self.assertNotIn("hunter", w.hide("my password is hunter"))
        for plain in ("the password is only known by the user", "i forgot my password for the router", "pass the salt"):
            self.assertEqual(w.hide(plain), plain)
