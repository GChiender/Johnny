from .base import Case
from .commands import Commands


class CommandLine(Commands, Case):
    def test_add_and_recall(self):
        record = self.cli("fact", "腕部相机", "已标定", "--source", "实验台", "--alias", "W-CAM")
        self.assertEqual(self.cli("recall", "w-cam")["facts"][0]["version"], record["version"])
        self.assertFalse(record["share"])

    def test_list_correct_and_erase(self):
        one = self.cli("fact", "网络拓扑", "单机", "--source", "草图", "--share")
        self.assertEqual(self.cli("shelf")["items"], [one])
        two = self.cli("fact", "网络拓扑", "双机", "--source", "改版", "--previous", one["version"])
        self.assertFalse(two["share"])
        self.assertEqual(self.cli("versions", two["version"]), [two, one])
        self.assertEqual(self.cli("erase-fact", two["version"])["removed"], 2)
        self.assertFalse(self.cli("recall", "网络拓扑")["facts"])

    def test_prior_as_of_and_bad_user_input(self):
        self.cli("fact", "地图", "离线", "--source", "配置")
        self.assertFalse(self.cli("recall", "地图", "--at", "2001-01-01T01:01:05Z")["facts"])
        self.assertIn("核对", self.cli("fact", "地图", "拟合", "--source", "工具", ok=False))
        self.assertIn("时区", self.cli("recall", "地图", "--at", "2027-01-01", ok=False))

    def test_command_recall_stays_project_local(self):
        self.cli("fact", "姿态约定", "欧拉角", "--source", "步骤二")
        self.project = self.directory
        self.assertFalse(self.cli("recall", "姿态约定")["facts"])
