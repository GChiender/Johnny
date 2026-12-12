import unittest
from johnny.lab import analyze


def sample(at=100, **kw):
    return dict({"time_ms":at,"observed_ms":at-10,"frame":"camera_optical","unit":"m",
        "sensor_ok":True,"stop":False,"cancel":False,"event":"observe"},**kw)


class Robot(unittest.TestCase):
    def replay(self, *events, **kw):
        return analyze("robot-agent",dict({"mode":"simulation","max_age_ms":50,"frame":"camera_optical",
                       "events":list(events)},**kw))

    def test_evidence_chain(self):
        r = self.replay(sample(), sample(115,event="propose"), sample(130,event="verified"))
        self.assertEqual(r["state"],"verified_in_simulation")
        self.assertFalse(r["can_execute"])
        self.assertEqual(len(r["timeline"]),3)

    def test_boundary_and_expiry(self):
        self.assertEqual(self.replay(sample(observed_ms=50))["state"],"observed")
        r = self.replay(sample(observed_ms=49),sample(140,event="propose"))
        self.assertEqual(r["state"],"hold")
        self.assertEqual(r["reason"],"stale")
        self.assertFalse(r["can_execute"])

    def test_cancel_and_stop_take_priority_and_latch(self):
        r = self.replay(sample(cancel=True,stop=True,sensor_ok=False),sample(110))
        self.assertEqual(r["state"],"stopped")
        self.assertEqual(self.replay(sample(cancel=True))["state"],"cancelled")

    def test_clock_fault(self):
        self.assertEqual(self.replay(sample(observed_ms=101))["reason"],"future")
        self.assertEqual(self.replay(sample(),sample(99))["reason"],"clock")
        self.assertEqual(self.replay(sample(),sample(100))["reason"],"clock")

    def test_frame_unit_and_sensor(self):
        for bad,reason in [({"frame":"world"},"frame"),({"unit":"mm"},"unit"),({"sensor_ok":False},"sensor")]:
            with self.subTest(bad=bad):
                self.assertEqual(self.replay(sample(**bad))["reason"],reason)

    def test_invalid_sequence_does_not_verify(self):
        for name in ("propose","verified"):
            self.assertEqual(self.replay(sample(event=name))["state"],"hold")
        self.assertEqual(self.replay()["state"],"unknown")

    def test_real_mode_and_invalid_flags_refused(self):
        with self.assertRaises(ValueError):
            self.replay(sample(),mode="live")
        for bad in ({"time_ms":True},{"sensor_ok":"false"},{"stop":0},{"event":"send"},{"observed_ms":-1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.replay(sample(**bad))

    def test_stop_after_a_hold_still_visible(self):
        r = self.replay(sample(sensor_ok=False), sample(200,stop=True))
        self.assertEqual(r["state"],"stopped")


def endpoint(**kw):
    return dict({"topic":"/camera","type":"sensor_msgs/msg/Image",
                 "reliability":"reliable","durability":"volatile"},**kw)


class ROS(unittest.TestCase):
    def audit(self, **kw):
        return analyze("ros2-audit",dict({"root":"map","required":["map","odom","base_link"],
               "transforms":[["map","odom"],["odom","base_link"]],"publishers":[endpoint()],
               "subscribers":[endpoint()]},**kw))

    def test_valid_offline_graph(self):
        r = self.audit()
        self.assertTrue(r["consistent"])
        self.assertFalse(r["runtime_verified"])

    def test_stronger_offer_accepted(self):
        self.assertTrue(self.audit(publishers=[endpoint(durability="transient_local")],
                             subscribers=[endpoint(reliability="best_effort")])["consistent"])

    def test_best_effort_cannot_meet_reliable_request(self):
        r = self.audit(publishers=[endpoint(reliability="best_effort")])
        self.assertIn("reliability:/camera",r["issues"])

    def test_durability_and_type(self):
        self.assertIn("durability:/camera",self.audit(subscribers=[endpoint(durability="transient_local")])["issues"])
        self.assertIn("type:/camera", self.audit(subscribers=[endpoint(type="std_msgs/msg/String")])["issues"])

    def test_missing_publisher(self):
        self.assertIn("missing:/camera",self.audit(publishers=[])["issues"])

    def test_partial_match_is_visible(self):
        r = self.audit(publishers=[endpoint(),endpoint(reliability="best_effort")])
        self.assertIn("partial:/camera",r["issues"])

    def test_ambiguous_parent_cycle_and_disconnected(self):
        cases = [([["a","b"],["b","a"]],"cycle"),
                 ([["map","base_link"],["odom","base_link"]],"parents:base_link"),
                 ([["map","odom"]],"disconnected:base_link")]
        for edges, problem in cases:
            with self.subTest(edges=edges):
                self.assertIn(problem,self.audit(transforms=edges)["issues"])

    def test_unsupported_qos_and_bad_names(self):
        for bad in ({"reliability":"auto"},{"topic":""},{"durability":"maybe"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.audit(publishers=[endpoint(**bad)])
        with self.assertRaises(ValueError):
            self.audit(transforms=[["map"]])


def pair(seed, **kw):
    return dict({"condition":"occlusion","seed":seed,"baseline":True,"candidate":True,
                 "incident":False,"latency_ms":15},**kw)


class Transfer(unittest.TestCase):
    def compare(self, *pairs, **kw):
        return analyze("sim2real",dict({"conditions":["occlusion"],"seeds":[1,2],
                       "max_latency_ms":20,"pairs":list(pairs)},**kw))

    def test_offline_only(self):
        r = self.compare(pair(1),pair(2,latency_ms=20))
        self.assertEqual(r["decision"],"review")
        self.assertFalse(r["hardware_authorized"])
        self.assertEqual(r["coverage"],1)

    def test_no_average_can_hide_incident(self):
        self.assertIn("incident",self.compare(pair(1),pair(2,incident=True))["issues"])

    def test_worst_stratum(self):
        r = self.compare(pair(1,candidate=False),pair(2),pair(1,condition="light",baseline=False),
                         pair(2,condition="light"),conditions=["occlusion","light"])
        self.assertEqual(r["decision"],"hold")
        self.assertIn("regression:occlusion",r["issues"])

    def test_missing_or_incomplete(self):
        self.assertEqual(self.compare(pair(1))["coverage"],.5)
        self.assertEqual(self.compare()["decision"],"hold")
        self.assertIn("unknown",self.compare(pair(1),pair(2,candidate=None))["issues"])

    def test_empty_success_set(self):
        self.assertEqual(self.compare(pair(1,baseline=False,candidate=False),
                                      pair(2,baseline=False,candidate=False))["decision"],"hold")

    def test_tail_latency(self):
        self.assertIn("latency",self.compare(pair(1),pair(2,latency_ms=21))["issues"])

    def test_duplicate_unplanned_and_malformed(self):
        for rows in ([pair(1),pair(1)],[pair(8)],[pair(1,condition="extra")],
                     [pair(1,candidate=1)],[pair(1,incident=None)],[pair(1,latency_ms=float("inf"))]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.compare(*rows)


class NewEvidence(unittest.TestCase):
    def test_preproposal_image_is_not_proof(self):
        r = analyze("robot-agent", {"mode":"simulation","max_age_ms":80,"frame":"camera_optical",
                       "events":[sample(),sample(115,event="propose"),sample(120,event="verified")]})
        self.assertEqual(r["state"],"hold")

    def test_verified_must_be_newer_than_proposal(self):
        r = analyze("robot-agent", {"mode":"simulation","max_age_ms":80,"frame":"camera_optical",
                       "events":[sample(),sample(120,event="propose"),
                                 sample(140,observed_ms=110,event="verified")]})
        self.assertEqual(r["reason"], "no-new-evidence")
        self.assertEqual(r["state"], "hold")

    def test_old_observations_cannot_replace_new_ones(self):
        r = analyze("robot-agent", {"mode":"simulation","max_age_ms":80,"frame":"camera_optical",
                       "events":[sample(),sample(120,observed_ms=86,event="propose")]})
        self.assertEqual(r["state"], "hold")
