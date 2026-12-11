import datetime
import json
import os


class LeaderboardManager:
    def __init__(self, filename="leaderboard.json", max_entries=5):
        self.filename = filename
        self.max_entries = max_entries
        self.data = {"scores": []}
        self.load_scores()

    def get_save_path(self):
        filename = self.filename
        if os.path.isabs(filename):
            return filename
        # Android private storage survives updates. Importing android.storage
        # is only attempted on a device, so a PC run never needs that package.
        if "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ:
            try:
                from android.storage import app_storage_path
                return os.path.join(app_storage_path(), os.path.basename(filename))
            except ImportError:
                pass
        root = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(root, filename)

    def load_scores(self):
        """Loads score records out from text storage file safely."""
        path = self.get_save_path()
        if os.path.exists(path):
            try:
                with open(path, "r") as file:
                    self.data = json.load(file)
            except (json.JSONDecodeError, IOError):
                self.data = {"scores": []}
        else:
            self.data = {"scores": []}
        if not isinstance(self.data, dict):
            self.data = {"scores": []}
        scores = self.data.get("scores")
        if not isinstance(scores, list):
            self.data["scores"] = []

    def save_scores(self):
        """Writes current local dictionary memory data to hardware space."""
        path = self.get_save_path()
        try:
            folder = os.path.dirname(path)
            if folder:
                os.makedirs(folder, exist_ok=True)
            with open(path, "w") as file:
                json.dump(self.data, file, indent=4)
        except IOError as error:
            print(f"File writing permission exception flagged: {error}")

    def is_high_score(self, score):
        """Checks if a game performance qualifies for a leaderboard rank placement."""
        scores_list = sorted(
            self.data.get("scores", []),
            key=lambda entry: entry.get("score", 0),
            reverse=True,
        )
        if len(scores_list) < self.max_entries:
            return True
        return score > scores_list[-1].get("score", 0)

    def add_score(self, name, score, difficulty="medium"):
        """Inserts record entries, handles sort positioning updates, and truncates excess rows."""
        today_str = datetime.date.today().isoformat()
        new_entry = {
            "name": str(name).upper()[:3],
            "score": int(score),
            "date": today_str,
            "difficulty": str(difficulty),
        }
        self.data["scores"].append(new_entry)
        self.data["scores"].sort(key=lambda entry: entry["score"], reverse=True)
        self.data["scores"] = self.data["scores"][: self.max_entries]
        self.save_scores()

    def get_scores(self):
        """Returns sorted structural ranking dictionary records arrays directly."""
        scores = list(self.data.get("scores", []))
        scores.sort(key=lambda entry: entry.get("score", 0), reverse=True)
        return scores

    def best_score(self):
        scores = self.get_scores()
        if not scores:
            return 0
        return int(scores[0].get("score", 0))

    def clear_scores(self):
        """Drop the board. Settings in the same file stay put."""
        self.data["scores"] = []
        self.save_scores()

    def get_setting(self, key, default):
        settings = self.data.get("settings")
        if not isinstance(settings, dict):
            return default
        return settings.get(key, default)

    def set_setting(self, key, value):
        # Settings live in the same file as the scores so Android has one save path.
        settings = self.data.get("settings")
        if not isinstance(settings, dict):
            settings = {}
            self.data["settings"] = settings
        settings[key] = value
        self.save_scores()
