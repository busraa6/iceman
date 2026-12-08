"""Iceman: a 2D maze game written with Tkinter.

Iceman has to collect the three ingredients of each level and reach the golden door
before the time runs out, while two enemies patrol the maze. Scores are saved per player
and shown on a leaderboard.

Run:  python iceman.py
"""

import os
import sys
import time
from tkinter import *
from tkinter import messagebox

from PIL import Image, ImageTk

try:  # sound is played with winsound, which is only available on Windows
    import winsound
except ImportError:
    winsound = None


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

def resource_path(*parts):
    """Absolute path to a bundled resource; works from source and from a PyInstaller build."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, *parts)


def image_path(name):
    return resource_path("assets", "images", name)


def sound_path(name):
    return resource_path("assets", "sounds", name)


ICON_PATH = resource_path("assets", "iceman.ico")


def set_icon(window):
    """Set the window icon; .ico files are not supported on every platform."""
    try:
        window.iconbitmap(ICON_PATH)
    except TclError:
        pass

# The leaderboard is stored in a writable per-user folder, so scores persist
# between runs of the packaged executable as well.
DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Iceman")
LEADERBOARD_FILE = os.path.join(DATA_DIR, "leaderboard.txt")


# ---------------------------------------------------------------------------
# Leaderboard
# ---------------------------------------------------------------------------

def load_scores():
    """Return {username: best score} from the leaderboard file."""
    scores = {}
    if not os.path.exists(LEADERBOARD_FILE):
        return scores
    with open(LEADERBOARD_FILE, "r", encoding="utf-8") as f:
        for line in f:
            if ":" not in line:
                continue
            name, _, score = line.rstrip("\n").rpartition(":")
            try:
                scores[name] = max(scores.get(name, 0), int(score))
            except ValueError:
                continue
    return scores


def save_score(username, score):
    """Store the score for a user, keeping only the best one."""
    scores = load_scores()
    scores[username] = max(scores.get(username, 0), score)
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(LEADERBOARD_FILE, "w", encoding="utf-8") as f:
        for name, value in ranked_scores(scores):
            f.write(f"{name}:{value}\n")


def ranked_scores(scores=None):
    """List of (username, score) sorted from the highest score to the lowest."""
    if scores is None:
        scores = load_scores()
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)


# ---------------------------------------------------------------------------
# Level configuration
# ---------------------------------------------------------------------------

# items: positions of the three ingredients; enemy1 moves vertically between y_min and y_max,
# enemy2 moves horizontally between x_min and x_max.
# time_bonus: (finished within N seconds, bonus points), checked in order.
LEVELS = {
    1: {
        "seconds": 50,
        "background": "level1.png",
        "item_image": ("strawberry.jpg", (35, 55)),
        "items": [(225, 60), (1142, 60), (1015, 234)],
        "enemy1": {"x": 205, "y": 135, "y_min": 135, "y_max": 455},
        "enemy2": {"x": 370, "y": 60, "x_min": 370, "x_max": 1050},
        "time_bonus": [(32, 40), (40, 30), (45, 20), (50, 10)],
    },
    2: {
        "seconds": 60,
        "background": "level2.png",
        "item_image": ("banana.png", (52, 55)),
        "items": [(175, 240), (680, 78), (925, 435)],
        "enemy1": {"x": 375, "y": 63, "y_min": 63, "y_max": 465},
        "enemy2": {"x": 515, "y": 240, "x_min": 515, "x_max": 995},
        "time_bonus": [(40, 40), (45, 30), (50, 20), (60, 10)],
    },
    3: {
        "seconds": 60,
        "background": "level3.png",
        "item_image": ("cocoa.png", (55, 55)),
        "items": [(311, 422), (639, 422), (997, 67)],
        "enemy1": {"x": 471, "y": 63, "y_min": 63, "y_max": 465},
        "enemy2": {"x": 623, "y": 230, "x_min": 623, "x_max": 1157},
        "time_bonus": [(40, 40), (45, 30), (50, 20), (60, 10)],
    },
}
LAST_LEVEL = max(LEVELS)
ITEM_POINTS = 20


class Game:
    """One playable level. Re-initialised for restarts and for the next level."""

    _session_counter = 0  # increases every time a level is (re)started

    def __init__(self, main, previous_screen, username, previous_window=None, x_main=63, y_main=50, level=1):
        # Every scheduled callback remembers the session it belongs to, so loops of an
        # old session (before a restart) stop instead of running twice as fast.
        Game._session_counter += 1
        self.session = Game._session_counter

        self.previous = previous_screen
        self.previous.destroy()
        if previous_window is not None:
            previous_window.destroy()
        self.stop_music()
        self.root = main
        self.username = username
        self.is_game_paused = True
        self.level = level
        config = LEVELS[level]

        # scores of the current and following levels are reset, earlier ones are kept
        if not hasattr(self, "level_scores"):
            self.level_scores = {}
        for lvl in LEVELS:
            if lvl >= level:
                self.level_scores[lvl] = 0

        self.second = config["seconds"]  # time limit of the level
        self.update_per_ms = 3  # enemy positions are updated every 3 ms
        self.time_bonus = config["time_bonus"]

        item_file, item_size = config["item_image"]
        self.image_item = ImageTk.PhotoImage(Image.open(image_path(item_file)).resize(item_size))
        self.background_image = ImageTk.PhotoImage(Image.open(image_path(config["background"])).resize((1270, 600)))

        self.item_positions = list(config["items"])
        self.item_collected = [False] * len(self.item_positions)

        e1, e2 = config["enemy1"], config["enemy2"]
        self.x_enemy1, self.y_enemy1 = e1["x"], e1["y"]
        self.y_min_enemy1, self.y_max_enemy1 = e1["y_min"], e1["y_max"]
        self.x_enemy2, self.y_enemy2 = e2["x"], e2["y"]
        self.x_min_enemy2, self.x_max_enemy2 = e2["x_min"], e2["x_max"]

        # frames
        self.level_label = Label(self.root, bg="#CCCCCC")
        self.game_area = LabelFrame(self.level_label, text=f"Level {self.level}", font=15, padx=0, pady=0, bg="white")
        self.buttons = LabelFrame(self.level_label, padx=0, pady=30, bg="#CCCCCC")
        self.music_state = StringVar(value="On")

        # control bar
        self.exit_button = Button(self.buttons, text="Quit", command=self.root.destroy, padx=30, pady=5, font=15, bg="#6BA3B9")
        self.restart_button = Button(self.buttons, text="Restart", command=self.reload, padx=30, pady=5, font=15, bg="#6BA3B9")
        self.time_left = Label(self.buttons, text=f"Time left:  {self.second}", padx=30, pady=5, font=15, bg="#CCCCCC",
                               relief=RIDGE, borderwidth=2)
        self.music_on_button = Radiobutton(self.buttons, text="Music On", variable=self.music_state, value="On",
                                           command=lambda: self.play_music("gaming_song.wav"), font=15, bg="#CCCCCC", pady=1)
        self.music_off_button = Radiobutton(self.buttons, text="Music Off", variable=self.music_state, value="Off",
                                            command=self.stop_music, font=15, bg="#CCCCCC", pady=1)

        self.exit_button.grid(row=0, column=0, rowspan=2, padx=80, sticky=W + E)
        self.restart_button.grid(row=0, column=1, rowspan=2, padx=80, sticky=W + E)
        self.time_left.grid(row=0, column=2, rowspan=2, padx=80, sticky=W + E)
        self.music_on_button.grid(row=0, column=3, padx=80, pady=0, sticky=W + E)
        self.music_off_button.grid(row=1, column=3, padx=80, pady=0, sticky=W + E)

        # characters, items and the other images
        self.background = Label(self.game_area, image=self.background_image)
        self.items = [Label(self.game_area, image=self.image_item, borderwidth=0) for _ in self.item_positions]
        self.main_char_image = ImageTk.PhotoImage(Image.open(image_path("iceman.png")).resize((57, 101)))
        self.main_char = Label(self.game_area, image=self.main_char_image, borderwidth=0)
        self.enemy_image = ImageTk.PhotoImage(Image.open(image_path("enemy.png")).resize((70, 80)))
        self.enemy_1 = Label(self.game_area, image=self.enemy_image, borderwidth=0)
        self.enemy_2 = Label(self.game_area, image=self.enemy_image, borderwidth=0)
        self.game_over_image = ImageTk.PhotoImage(Image.open(image_path("iceman_sad.jpg")))
        self.win_level_image = ImageTk.PhotoImage(Image.open(image_path("iceman_happy.png")))
        self.star_image = ImageTk.PhotoImage(Image.open(image_path("star.png")).resize((65, 61)))
        self.empty_star_image = ImageTk.PhotoImage(Image.open(image_path("empty_star.png")).resize((65, 61)))
        self.opened_door_image = ImageTk.PhotoImage(Image.open(image_path("opened_door.png")).resize((50, 200)))
        self.opened_door = Label(self.game_area, image=self.opened_door_image, borderwidth=0)
        self.final_screen_f = LabelFrame(self.root, bg="#1DB1A7")
        self.ending_image = ImageTk.PhotoImage(Image.open(image_path("ending_image.png")).resize((700, 720)))
        self.final_icecream = Label(self.final_screen_f, image=self.ending_image, borderwidth=0)

        # starting position of Iceman
        self.x_main = x_main
        self.y_main = y_main

        self.change_in_position_of_enemy = 1  # pixels per enemy update
        self.collected_items = 0
        self.distance_to_interact = 67  # distance threshold for items and enemies

        self.start = time.time()
        self.time = 0.0

        # arrow keys currently held down
        self.keypress_list = []
        self.root.bind("<KeyPress>", self.on_press)
        self.root.bind("<KeyRelease>", self.on_release)

        self.generating_the_level()

    # ------------------------------------------------------------------ helpers

    def schedule(self, ms, callback):
        """root.after() that is ignored if the level was restarted in the meantime."""
        session = self.session
        self.root.after(ms, lambda: callback() if Game._session_counter == session else None)

    @property
    def level_score(self):
        return self.level_scores[self.level]

    @level_score.setter
    def level_score(self, value):
        self.level_scores[self.level] = value

    @property
    def total_score(self):
        return sum(self.level_scores.values())

    def distance_to(self, x, y):
        return ((self.x_main - x) ** 2 + (self.y_main - y) ** 2) ** 0.5

    # ------------------------------------------------------------------ sound

    @staticmethod
    def play_music(music_file_name):
        """Play a sound file; short effects play once, background music loops."""
        if winsound is None:
            return
        flags = winsound.SND_ASYNC
        if music_file_name not in ("winning_sound.wav", "game_over_sound.wav", "collect.wav"):
            flags |= winsound.SND_LOOP
        winsound.PlaySound(sound_path(music_file_name), flags)

    @staticmethod
    def stop_music():
        if winsound is not None:
            winsound.PlaySound(None, 0)

    # ------------------------------------------------------------------ leaderboard window

    @staticmethod
    def open_leaderboard():
        """Show the ranked leaderboard; the top three rows are highlighted."""
        leaderboard_window = Toplevel()
        leaderboard_window.title("Leaderboard")
        set_icon(leaderboard_window)
        leaderboard_window.geometry("530x640")
        leaderboard_window.resizable(False, True)

        Label(leaderboard_window, text="  LEADERBOARD  ", font=("Arial", 28), bg="orange", fg="yellow",
              padx=100, pady=20, relief=RAISED).grid(row=0, column=0, columnspan=2)
        Label(leaderboard_window, text="Username", font=("Arial", 15), bg="#FF9933", fg="black", padx=140,
              pady=10, relief=RAISED, anchor=W).grid(row=1, column=0, sticky=W + E)
        Label(leaderboard_window, text="Score", font=("Arial", 15), bg="#FF9933", fg="black", padx=30,
              pady=10, relief=RAISED).grid(row=1, column=1, sticky=W + E)

        records = ranked_scores()
        if not records:
            Label(leaderboard_window, text="There is no record", bg="white", font=("Arial", 15)).grid(
                row=2, column=0, columnspan=2, sticky=W + E)
            return

        row_colors = ["#FF3333", "#FF6666", "#FF9999"]
        for rank, (name, score) in enumerate(records, start=1):
            color = row_colors[rank - 1] if rank <= len(row_colors) else "#FFE5CC"
            Label(leaderboard_window, text=f"{rank}.     {name}", font=15, anchor=W, relief=RAISED, pady=5,
                  bg=color).grid(row=rank + 1, column=0, sticky=W + E + N + S)
            Label(leaderboard_window, text=f"{score}", font=15, relief=RAISED, pady=5,
                  bg=color).grid(row=rank + 1, column=1, sticky=W + E)

    # ------------------------------------------------------------------ input

    def on_press(self, event):
        key = event.keysym.lower()
        if key not in self.keypress_list:
            self.keypress_list.append(key)

    def on_release(self, event):
        key = event.keysym.lower()
        if key in self.keypress_list:
            self.keypress_list.remove(key)

    # ------------------------------------------------------------------ game loop

    def counter(self):
        """Count down the remaining time; the label turns red for the last seconds."""
        if self.is_game_paused:
            return
        if self.second > 0:
            self.second -= 1
            color = "#EA9191" if self.second < 4 else "#CCCCCC"
            self.time_left.config(text=f"Time left:  {self.second}", bg=color)
            self.schedule(1000, self.counter)
        else:
            self.game_over()

    def player_movement(self):
        """Move Iceman according to the arrow keys that are held down."""
        if self.is_game_paused:
            return
        if "down" in self.keypress_list:
            self.move_down()
        if "up" in self.keypress_list:
            self.move_up()
        if "left" in self.keypress_list:
            self.move_left()
        if "right" in self.keypress_list:
            self.move_right()
        self.schedule(13, self.player_movement)

    def is_item_collected(self):
        """Collect an item when Iceman is close enough to it (20 points each)."""
        for i, (x, y) in enumerate(self.item_positions):
            if not self.item_collected[i] and self.distance_to(x, y) <= self.distance_to_interact:
                self.play_music("collect.wav")
                self.items[i].destroy()
                self.item_collected[i] = True
                self.level_score += ITEM_POINTS
                self.collected_items += 1
                if self.music_state.get() == "On":
                    self.root.after(1000, lambda: self.play_music("gaming_song.wav"))
                return

    def game_over(self):
        """Called when an enemy catches Iceman or the time runs out."""
        self.is_game_paused = True
        self.play_music("game_over_sound.wav")
        self.level_score = 0

        game_over_window = Toplevel()
        game_over_window.title("Game Over")
        set_icon(game_over_window)
        game_over_window.resizable(False, False)

        game_over_frame = LabelFrame(game_over_window, bg="#EA9191")
        game_over_frame.pack()
        Label(game_over_frame, image=self.game_over_image, borderwidth=0).grid(row=0, column=0, rowspan=2)
        Label(game_over_frame, text="GAME OVER\n\n\nYour ice cream has melted", font=("Comic Sans MS", 18, "bold"),
              fg="white", bg="#EA9191", padx=15).grid(row=0, column=1)
        Button(game_over_frame, text="Try Again", font=("Comic Sans MS", 14),
               command=lambda: self.reload(game_over_window)).grid(row=1, column=1)

    def reload(self, window=None):
        """Restart the current level."""
        if window is not None:
            window.destroy()
        self.level_label.destroy()
        self.__init__(self.root, self.previous, self.username, level=self.level)

    # ------------------------------------------------------------------ enemies

    def check_enemy(self, x, y, continue_with):
        if self.distance_to(x, y) <= self.distance_to_interact:
            self.game_over()
        else:
            self.schedule(self.update_per_ms, continue_with)

    def move_down_enemy1(self):
        """The first enemy patrols vertically between its two end points."""
        if self.is_game_paused:
            return
        if self.y_enemy1 <= self.y_max_enemy1:
            self.y_enemy1 += self.change_in_position_of_enemy
            self.enemy_1.place(x=self.x_enemy1, y=self.y_enemy1)
            self.check_enemy(self.x_enemy1, self.y_enemy1, self.move_down_enemy1)
        else:
            self.schedule(self.update_per_ms, self.move_up_enemy1)

    def move_up_enemy1(self):
        if self.is_game_paused:
            return
        if self.y_enemy1 > self.y_min_enemy1:
            self.y_enemy1 -= self.change_in_position_of_enemy
            self.enemy_1.place(x=self.x_enemy1, y=self.y_enemy1)
            self.check_enemy(self.x_enemy1, self.y_enemy1, self.move_up_enemy1)
        else:
            self.schedule(self.update_per_ms, self.move_down_enemy1)

    def move_right_enemy2(self):
        """The second enemy patrols horizontally between its two end points."""
        if self.is_game_paused:
            return
        if self.x_enemy2 < self.x_max_enemy2:
            self.x_enemy2 += self.change_in_position_of_enemy
            self.enemy_2.place(x=self.x_enemy2, y=self.y_enemy2)
            self.check_enemy(self.x_enemy2, self.y_enemy2, self.move_right_enemy2)
        else:
            self.schedule(self.update_per_ms, self.move_left_enemy2)

    def move_left_enemy2(self):
        if self.is_game_paused:
            return
        if self.x_enemy2 > self.x_min_enemy2:
            self.x_enemy2 -= self.change_in_position_of_enemy
            self.enemy_2.place(x=self.x_enemy2, y=self.y_enemy2)
            self.check_enemy(self.x_enemy2, self.y_enemy2, self.move_left_enemy2)
        else:
            self.schedule(self.update_per_ms, self.move_right_enemy2)

    # ------------------------------------------------------------------ level end

    def win_the_level(self):
        """Iceman reached the door: compute the score and show the result window."""
        self.is_game_paused = True
        self.opened_door.place(x=1221, y=385)
        self.stop_music()
        self.time = time.time() - self.start

        # bonus points for finishing fast
        for limit, bonus in self.time_bonus:
            if self.time <= limit:
                self.level_score += bonus
                break

        save_score(self.username, self.total_score)

        win_window = Toplevel()
        win_window.title(f"Level {self.level} completed!")
        set_icon(win_window)
        win_window.resizable(False, False)
        win_frame = LabelFrame(win_window, bg="#9204FA")
        win_frame.pack()
        self.play_music("winning_sound.wav")
        Label(win_frame, image=self.win_level_image, borderwidth=0).grid(row=0, column=0, rowspan=3)
        Label(win_frame, text=f"Level {self.level} completed!\n You finished in {self.time:.2f} seconds!\n\n"
                              f"Your score: {self.level_score}",
              font=("bold", 22), bg="#9204FA", fg="white").grid(row=0, column=1, columnspan=3)

        # one star per collected ingredient
        for i in range(3):
            star = self.star_image if i < self.collected_items else self.empty_star_image
            Label(win_frame, image=star, borderwidth=0).grid(row=1, column=i + 1, padx=0)

        Button(win_frame, text="Restart", command=lambda: self.reload(win_window), padx=20, pady=10, font=12,
               bg="violet").grid(row=2, column=2, padx=10)
        Button(win_frame, text="Leaderboard", padx=20, pady=10, bg="violet", font=12,
               command=self.open_leaderboard).grid(row=2, column=1, padx=10)

        if self.level < LAST_LEVEL:
            Button(win_frame, text="Next Level", padx=20, pady=10, bg="violet", font=12,
                   command=lambda: self.__init__(self.root, self.level_label, self.username,
                                                 previous_window=win_window, level=self.level + 1)
                   ).grid(row=2, column=3, padx=10)
        else:
            Button(win_frame, text="Ice-cream time!", padx=20, pady=10, bg="violet", font=10,
                   command=lambda: self.final_screen(win_window)).grid(row=2, column=3, padx=10)

    def final_screen(self, window):
        """Final screen after the last level, with the total score and rank."""
        window.destroy()
        self.level_label.destroy()
        self.final_screen_f.pack()
        self.play_music("Ice-Cream-Truck-Bells.wav")
        self.final_icecream.grid(row=0, column=0, rowspan=2)
        self.open_leaderboard()

        names = [name for name, _ in ranked_scores()]
        rank = names.index(self.username) + 1 if self.username in names else len(names) + 1
        Label(self.final_screen_f, text="Your ice-cream is ready!\n Bon Appetit!\n\n"
                                        f"Your total score:  {self.total_score}\n"
                                        f"Your rank:  #{rank}\n\n"
                                        f"Thanks for playing!",
              font=("Amaze", 26), fg="white", bg="#1DB1A7", padx=20).grid(row=0, column=1)
        Button(self.final_screen_f, text="Quit", bg="#CCCCCC", fg="black", padx=45, pady=25, font=15,
               command=self.root.destroy).grid(row=1, column=1)

    # ------------------------------------------------------------------ movement and walls
    # Walls are encoded as the coordinates where Iceman is blocked in each direction.

    def move_right(self):
        """Increase Iceman's x coordinate unless a wall of the current level blocks it."""
        if self.is_game_paused:
            return
        if self.level == 1:
            if self.x_main == 75:
                if 434 <= self.y_main <= 458:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 243:
                if 158 <= self.y_main <= 206 or 432 <= self.y_main <= 458:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 675:
                if self.y_main == 50:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 879:
                if self.y_main == 50 or 386 <= self.y_main <= 458:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 1167:
                if 410 <= self.y_main <= 482:
                    self.win_the_level()
            else:
                self.x_main += 2
                self.main_char.place(x=self.x_main, y=self.y_main)

        elif self.level == 2:
            if self.x_main == 401:
                if 438 <= self.y_main <= 462:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 193:
                if 42 <= self.y_main <= 68 or 394 <= self.y_main <= 462:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 605:
                if not 394 <= self.y_main <= 462:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 81:
                if 42 <= self.y_main <= 254 or 394 <= self.y_main <= 462:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 563:
                if 206 <= self.y_main <= 254 or 394 <= self.y_main <= 462:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 695:
                if 206 <= self.y_main <= 254 or 394 <= self.y_main <= 462:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 813:
                if 42 <= self.y_main <= 254:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 1041:
                if 42 <= self.y_main <= 64:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 1167:
                if 410 <= self.y_main <= 482:
                    self.win_the_level()
            else:
                self.x_main += 2
                self.main_char.place(x=self.x_main, y=self.y_main)

        elif self.level == 3:
            if self.x_main == 111 or self.x_main == 1061:
                if 44 <= self.y_main <= 250 or 392 <= self.y_main <= 462:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 347:
                if 44 <= self.y_main <= 250:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 509:
                if 44 <= self.y_main <= 70:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 727:
                if 44 <= self.y_main <= 70 or 212 <= self.y_main <= 462:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 877:
                if 212 <= self.y_main <= 250:
                    self.x_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 1167:
                if 410 <= self.y_main <= 482:
                    self.win_the_level()
            else:
                self.x_main += 2
                self.main_char.place(x=self.x_main, y=self.y_main)

        self.is_item_collected()

    def move_left(self):
        """Decrease Iceman's x coordinate unless a wall of the current level blocks it."""
        if self.is_game_paused:
            return
        if self.level == 1:
            if self.x_main == 51:
                pass
            elif self.x_main == 183:
                if 422 <= self.y_main <= 458:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 351:
                if 158 <= self.y_main <= 206 or 432 <= self.y_main <= 458:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 627:
                if 50 <= self.y_main <= 290 or 432 <= self.y_main <= 458:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 783:
                if self.y_main == 50:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 1107:
                if 50 <= self.y_main <= 242 or 386 <= self.y_main <= 458:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 975:
                if not 194 <= self.y_main <= 242:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            else:
                self.x_main -= 2
                self.main_char.place(x=self.x_main, y=self.y_main)

        elif self.level == 2:
            if self.x_main == 51:
                pass
            elif self.x_main == 351:
                if 42 <= self.y_main <= 68 or 206 <= self.y_main <= 254 or 394 <= self.y_main <= 462:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 283:
                if 42 <= self.y_main <= 68 or 394 <= self.y_main <= 462:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 493:
                if 438 <= self.y_main <= 462:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 657:
                if 206 <= self.y_main <= 254:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 751:
                if 206 <= self.y_main <= 254 or 394 <= self.y_main <= 462:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 703:
                if not 394 <= self.y_main <= 462:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 791:
                if 206 <= self.y_main <= 462:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 991:
                if 42 <= self.y_main <= 68 or 206 <= self.y_main <= 254 or 394 <= self.y_main <= 462:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 905:
                if 42 <= self.y_main <= 254:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 1131:
                if 42 <= self.y_main <= 68:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            else:
                self.x_main -= 2
                self.main_char.place(x=self.x_main, y=self.y_main)

        elif self.level == 3:
            if self.x_main == 49:
                pass
            elif self.x_main == 439:
                if 44 <= self.y_main <= 70 or 212 <= self.y_main <= 250:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 601:
                if 44 <= self.y_main <= 70:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 781:
                if 44 <= self.y_main <= 250 or 388 <= self.y_main <= 462:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 971:
                if 212 <= self.y_main <= 250:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.x_main == 1113:
                if 44 <= self.y_main <= 70 or 212 <= self.y_main <= 462:
                    self.x_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            else:
                self.x_main -= 2
                self.main_char.place(x=self.x_main, y=self.y_main)

        self.is_item_collected()

    def move_up(self):
        """Decrease Iceman's y coordinate (move up) unless a wall of the current level blocks it."""
        if self.is_game_paused:
            return
        if self.level == 1:
            if self.y_main == 50:
                pass
            elif self.y_main == 434:
                if not (75 < self.x_main <= 171 or 255 <= self.x_main <= 615):
                    self.y_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.y_main == 158:
                if not 255 <= self.x_main <= 339:
                    self.y_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.y_main == 386:
                if not 891 <= self.x_main <= 1095:
                    self.y_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.y_main == 194:
                if not 975 <= self.x_main <= 1167:
                    self.y_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            else:
                self.y_main -= 2
                self.main_char.place(x=self.x_main, y=self.y_main)

        elif self.level == 2:
            if self.y_main == 42:
                pass
            elif self.y_main == 206:
                if (351 < self.x_main <= 401 or 493 <= self.x_main <= 563 or 657 <= self.x_main <= 695
                        or 991 <= self.x_main <= 1041 or 1131 <= self.x_main <= 1167):
                    self.y_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.y_main == 394:
                if (751 <= self.x_main <= 813 or 51 <= self.x_main <= 81 or 351 < self.x_main <= 401
                        or 493 <= self.x_main <= 563 or 657 <= self.x_main <= 695 or 991 <= self.x_main <= 1041
                        or 1131 <= self.x_main <= 1167):
                    self.y_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.y_main == 438:
                if not 403 <= self.x_main <= 491:
                    self.y_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            else:
                self.y_main -= 2
                self.main_char.place(x=self.x_main, y=self.y_main)

        elif self.level == 3:
            if self.y_main == 44:
                pass
            elif self.y_main == 212:
                if 439 < self.x_main <= 509 or 601 <= self.x_main <= 727 or 1113 <= self.x_main <= 1167:
                    self.y_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.y_main == 388:
                if (49 <= self.x_main <= 111 or 439 <= self.x_main <= 509 or 781 <= self.x_main <= 877
                        or 971 <= self.x_main <= 1061):
                    self.y_main -= 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            else:
                self.y_main -= 2
                self.main_char.place(x=self.x_main, y=self.y_main)

        self.is_item_collected()

    def move_down(self):
        """Increase Iceman's y coordinate (move down) unless a wall of the current level blocks it."""
        if self.is_game_paused:
            return
        if self.level == 1:
            if self.y_main == 458:
                pass
            elif self.y_main == 290:
                if not 351 <= self.x_main <= 615:
                    self.y_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.y_main == 206:
                if not 255 <= self.x_main <= 339:
                    self.y_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.y_main == 50:
                if not (687 <= self.x_main <= 771 or 891 <= self.x_main <= 1167):
                    self.y_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.y_main == 242:
                if not 975 <= self.x_main <= 1095:
                    self.y_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            else:
                self.y_main += 2
                self.main_char.place(x=self.x_main, y=self.y_main)

        elif self.level == 2:
            if self.y_main == 462:
                pass
            elif self.y_main == 68:
                if not (51 <= self.x_main <= 349 or 791 <= self.x_main <= 989 or 1043 <= self.x_main <= 1129):
                    self.y_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.y_main == 254:
                if (751 <= self.x_main <= 813 or 51 <= self.x_main <= 81 or 351 < self.x_main <= 401
                        or 493 <= self.x_main <= 563 or 991 <= self.x_main <= 1041 or 1131 <= self.x_main <= 1167):
                    self.y_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            else:
                self.y_main += 2
                self.main_char.place(x=self.x_main, y=self.y_main)

        elif self.level == 3:
            if self.y_main == 462:
                pass
            elif self.y_main == 70:
                if 439 <= self.x_main <= 509 or 601 <= self.x_main <= 727 or 1113 <= self.x_main <= 1167:
                    self.y_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            elif self.y_main == 250:
                if (49 <= self.x_main <= 111 or 439 <= self.x_main <= 509 or 781 <= self.x_main <= 877
                        or 971 <= self.x_main <= 1061):
                    self.y_main += 2
                    self.main_char.place(x=self.x_main, y=self.y_main)
            else:
                self.y_main += 2
                self.main_char.place(x=self.x_main, y=self.y_main)

        self.is_item_collected()

    # ------------------------------------------------------------------ setup

    def generating_the_level(self):
        """Place the game area, items, enemies and Iceman, then start the loops."""
        self.level_label.pack()
        self.game_area.grid(row=0, column=0, sticky=W + E)
        self.buttons.grid(row=1, column=0, padx=0, pady=0, sticky=W + E)

        self.background.pack(pady=0, padx=0)
        for label, (x, y) in zip(self.items, self.item_positions):
            label.place(x=x, y=y)
        self.main_char.place(x=self.x_main, y=self.y_main)
        self.enemy_1.place(x=self.x_enemy1, y=self.y_enemy1)
        self.enemy_2.place(x=self.x_enemy2, y=self.y_enemy2)

        messagebox.showinfo("Controls", f"Collect the items and reach the gold door in {self.second} seconds!\n"
                                        "Use the arrow keys to control Iceman!")

        self.play_music("gaming_song.wav")

        self.is_game_paused = False
        self.keypress_list.clear()
        self.root.focus_force()
        self.schedule(1000, self.counter)
        self.start = time.time()
        self.player_movement()
        self.move_down_enemy1()
        self.move_right_enemy2()


# ---------------------------------------------------------------------------
# Entrance screen
# ---------------------------------------------------------------------------

ABOUT_TEXT = (
    "Iceman is a 2D adventure game.\n"
    "Iceman is a superhero who tries to collect the ingredients of an ice cream in the given time.\n"
    "Some enemies do not like ice cream and try to stop him.\n"
    "There are 3 levels. Scores are saved for every player according to\n"
    "how fast they finish the levels and how many ingredients they collect.\n\n\n"
    "Move Iceman with the arrow keys. If an enemy catches you, the game is over.\n\n"
    "You can see your score on the leaderboard.\n"
    "Have fun!\n\n\n"
    "- Büşra Şahin"
)


class EntranceScreen:
    """Start menu: play, leaderboard, about, music and quit."""

    def __init__(self, root):
        self.root = root
        self.log_in = None

        self.entrance = LabelFrame(root)
        self.entrance.pack()

        self.entrance_image = ImageTk.PhotoImage(Image.open(image_path("entrance.jpg")).resize((1300, 700)))
        Label(self.entrance, image=self.entrance_image).grid(row=0)

        buttons = LabelFrame(self.entrance, padx=20, pady=7, bg="#CCFFFF")
        buttons.grid(row=1, padx=0, ipady=0)

        Button(buttons, text="About", padx=14, pady=8, font=10, bg="#5eb4f5",
               command=self.about).grid(row=0, column=0, padx=40, rowspan=2)
        Button(buttons, text="Leaderboard", command=Game.open_leaderboard, padx=14, pady=8, font=15,
               bg="#5eb4f5").grid(row=0, column=1, padx=60, rowspan=2)
        Button(buttons, text="PLAY", command=self.starting, padx=40, pady=8, bg="orange",
               font=("bold", 15)).grid(row=0, column=2, padx=60, rowspan=2)
        Button(buttons, text="Quit", command=root.destroy, padx=32, pady=8, font=10,
               bg="#5eb4f5").grid(row=0, column=3, padx=60, rowspan=2)

        self.music = StringVar(value="on")
        Radiobutton(buttons, text="Music On", variable=self.music, value="on",
                    command=lambda: Game.play_music("Ice-Cream-Truck-Bells.wav"), font=5,
                    bg="#CCFFFF").grid(row=0, column=4, padx=52, pady=0)
        Radiobutton(buttons, text="Music Off", variable=self.music, value="off", command=Game.stop_music, font=5,
                    bg="#CCFFFF", anchor=E).grid(row=1, column=4, padx=52, pady=0)

        Game.play_music("Ice-Cream-Truck-Bells.wav")

    def about(self):
        about_window = Toplevel(self.root)
        about_window.title("About Iceman")
        set_icon(about_window)
        about_window.resizable(False, False)
        about_window.geometry("720x430")
        Label(about_window, text=ABOUT_TEXT, font=("Arial", 12), fg="#A349A4").pack(pady=15)
        Button(about_window, text="OK", padx=30, pady=10, command=about_window.destroy, bg="violet").pack(pady=20)

    def starting(self):
        """Ask for a username before the game starts."""
        self.log_in = Toplevel(self.root)
        self.log_in.title("Log in")
        set_icon(self.log_in)
        self.log_in.geometry("378x290")
        self.log_in.resizable(False, False)

        Label(self.log_in, text="LOG IN", bg="teal", fg="white", padx=50, pady=30,
              font=("Arial", 20)).grid(row=0, column=0, columnspan=2, sticky=W + E)
        Label(self.log_in, text="Username: ", bd=2, pady=30, font=("Arial", 10)).grid(row=1, column=0)
        user_name = Entry(self.log_in, width=20, font=("Arial", 20))
        user_name.grid(row=1, column=1, pady=30)
        user_name.focus_set()
        user_name.bind("<Return>", lambda _: self.logging_in(user_name.get()))
        Button(self.log_in, text="SUBMIT", bg="grey", fg="black", font=2, padx=50, pady=20,
               command=lambda: self.logging_in(user_name.get())).grid(row=2, column=0, columnspan=2, pady=1)

    def logging_in(self, username):
        username = username.strip().replace(":", "")
        if not username:
            messagebox.showwarning("Invalid Username", "Please enter a valid username", parent=self.log_in)
            return
        self.log_in.destroy()
        Game(self.root, self.entrance, username)


def main():
    root = Tk()
    root.title("Iceman")
    set_icon(root)
    root.geometry("1320x800")
    root.resizable(False, False)
    EntranceScreen(root)
    root.mainloop()
    Game.stop_music()


if __name__ == "__main__":
    main()
