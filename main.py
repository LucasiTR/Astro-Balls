import os

import pygame
from asteroid import Asteroid
from asteroidfield import AsteroidField
from audio import init as init_audio
from audio import play
from constants import (
    ASTEROID_MIN_RADIUS,
    PLAYER_RESPAWN_SECONDS,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
)
from controls import TouchController
from logger import log_event, log_state
from main_menu import MainMenu, load_font
from player import Player
from shot import Shot
from viewport import fit_rect, present

MENU = "MENU"
PLAYING = "PLAYING"
SCORES = "SCORES"
GAME_OVER = "GAME_OVER"


def is_android_device() -> bool:
    # python-for-android sets ANDROID_ARGUMENT. A space in that name is not the real variable.
    return "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ


def begin_round(updatable, drawable, shots, asteroids):
    """Build a fresh board. Containers have to be real groups before the sprites are created."""
    updatable.empty()
    drawable.empty()
    shots.empty()
    asteroids.empty()
    Player.containers = (updatable, drawable)
    Shot.containers = (shots, updatable, drawable)
    Asteroid.containers = (asteroids, updatable, drawable)
    AsteroidField.containers = updatable
    player = Player(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
    AsteroidField()
    return player


def make_window():
    pygame.display.set_caption("Astro-Balls")
    if is_android_device():
        info = pygame.display.Info()
        size = (info.current_w, info.current_h)
        if size[0] <= 1 or size[1] <= 1:
            size = (SCREEN_WIDTH, SCREEN_HEIGHT)
        return pygame.display.set_mode(size, pygame.FULLSCREEN)
    return pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.RESIZABLE)


def _post_demo_events(frame, state):
    """Drive a headless run. Off unless ASTRO_DEMO=1, so a normal launch is unchanged.

    Posted key events show up in the queue but do not flip pygame.key.get_pressed()
    on this pygame build, so the demo uses the same mouse and finger events the
    on-screen controls already understand. A real keyboard still uses get_pressed.
    """
    if os.environ.get("ASTRO_DEMO") != "1":
        return
    if state == MENU and frame == 8:
        play_button = (SCREEN_WIDTH // 2 - 160, SCREEN_HEIGHT // 2 + 40)
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=play_button, button=1))
    if state == PLAYING and frame == 12:
        # Up and to the right of the stick: turn right and thrust. Held until a button-up.
        stick = (190, SCREEN_HEIGHT - 200)
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=stick, button=1))
        fire = (SCREEN_WIDTH - 250, SCREEN_HEIGHT - 120)
        pygame.event.post(
            pygame.event.Event(
                pygame.FINGERDOWN,
                finger_id=1,
                x=fire[0] / SCREEN_WIDTH,
                y=fire[1] / SCREEN_HEIGHT,
                dx=0,
                dy=0,
            )
        )


def _save_surface(surface, env_name):
    path = os.environ.get(env_name)
    if not path:
        return
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    pygame.image.save(surface, path)


def _back_key(event) -> bool:
    if event.type != pygame.KEYDOWN:
        return False
    keys = [pygame.K_ESCAPE]
    back = getattr(pygame, "K_AC_BACK", None)
    if back is not None:
        keys.append(back)
    return event.key in keys


def _background_event(event) -> bool:
    names = ("APP_WILLENTERBACKGROUND", "APP_DIDENTERBACKGROUND")
    return any(event.type == getattr(pygame, name) for name in names if hasattr(pygame, name))


def _foreground_event(event) -> bool:
    names = ("APP_WILLENTERFOREGROUND", "APP_DIDENTERFOREGROUND")
    return any(event.type == getattr(pygame, name) for name in names if hasattr(pygame, name))


def _draw_game_over(surface, font, big_font, score, initials, qualifies):
    surface.fill("black")
    title = big_font.render("GAME OVER", True, "white")
    surface.blit(title, title.get_rect(center=(SCREEN_WIDTH // 2, 180)))
    points = font.render(f"Score  {score}", True, "white")
    surface.blit(points, points.get_rect(center=(SCREEN_WIDTH // 2, 280)))
    if qualifies:
        shown = (initials + "_")[:3]
        prompt = font.render(f"Initials  {shown}", True, (120, 220, 255))
        surface.blit(prompt, prompt.get_rect(center=(SCREEN_WIDTH // 2, 360)))
        help_line = font.render("Type 3 letters, then Enter", True, (180, 180, 180))
    else:
        help_line = font.render("Enter returns to the menu", True, (180, 180, 180))
    surface.blit(help_line, help_line.get_rect(center=(SCREEN_WIDTH // 2, 440)))


def main():
    if is_android_device():
        os.environ.setdefault("SDL_ANDROID_ORIENTATION", "LandscapeLeft")
    if not pygame.get_init():
        pygame.mixer.pre_init(44100, -16, 2, 512)
    pygame.init()
    pygame.font.init()
    try:
        if pygame.mixer.get_init() is None:
            pygame.mixer.init(44100, -16, 2, 512)
    except pygame.error:
        pass
    init_audio()

    screen = make_window()
    game_surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    clock = pygame.time.Clock()
    menu = MainMenu()
    touch = TouchController()
    font = load_font(28)
    big_font = load_font(64)

    updatable = pygame.sprite.Group()
    drawable = pygame.sprite.Group()
    shots = pygame.sprite.Group()
    asteroids = pygame.sprite.Group()

    state = MENU
    player = None
    score = 0
    lives = 3
    respawn_timer = 0.0
    player_alive = False
    initials = ""
    qualifies = False
    paused = False
    fullscreen = is_android_device()
    dt = 0.0
    frame = 0
    max_frames = int(os.environ.get("ASTRO_MAX_FRAMES", "0") or "0")
    fast = os.environ.get("ASTRO_FAST") == "1"
    stats = {
        "frames": 0,
        "score": 0,
        "max_shots": 0,
        "max_asteroids": 0,
        "max_abs_rotation": 0.0,
        "moved": False,
    }

    while True:
        log_state()
        frame += 1
        stats["frames"] = frame
        _post_demo_events(frame, state)
        events = pygame.event.get()

        quit_game = False
        escaped = False
        for event in events:
            if event.type == pygame.QUIT:
                quit_game = True
            elif event.type == pygame.VIDEORESIZE and not is_android_device() and not fullscreen:
                screen = pygame.display.set_mode((max(event.w, 320), max(event.h, 240)), pygame.RESIZABLE)
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11 and not is_android_device():
                fullscreen = not fullscreen
                if fullscreen:
                    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                else:
                    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.RESIZABLE)
            elif _background_event(event):
                paused = True
            elif _foreground_event(event):
                paused = False
            elif _back_key(event):
                escaped = True
        if quit_game:
            return stats
        if escaped:
            if state == MENU:
                return stats
            state = MENU
            touch.clear()

        dest = fit_rect(screen.get_size())
        game_surface.fill("black")

        if state == MENU:
            if not escaped:
                choice = menu.process_events(events, screen.get_size(), dest)
                if choice == PLAYING:
                    player = begin_round(updatable, drawable, shots, asteroids)
                    score = 0
                    lives = 3
                    respawn_timer = 0.0
                    player_alive = True
                    touch.clear()
                    state = PLAYING
                elif choice == SCORES:
                    state = SCORES
            if state == MENU:
                menu.draw(game_surface)

        elif state == SCORES:
            if not escaped:
                for event in events:
                    if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        state = MENU
                    elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                        state = MENU
            if state == SCORES:
                menu.draw_scores(game_surface)

        elif state == PLAYING:
            signals = touch.process_events(events, screen.get_size(), dest)
            if player_alive and player is not None:
                player.touch = signals
            if not paused:
                updatable.update(dt)
                hit_player = False
                for asteroid in list(asteroids):
                    if (
                        player_alive
                        and not hit_player
                        and player is not None
                        and not player.invincible
                        and asteroid.collides_with(player)
                    ):
                        hit_player = True
                        play("explosion")
                        lives -= 1
                        log_event("player_hit", lives=lives, score=score)
                        player.kill()
                        player_alive = False
                        if lives <= 0:
                            log_event("game_over", score=score)
                            qualifies = menu.leaderboard.is_high_score(score)
                            initials = ""
                            state = GAME_OVER
                        else:
                            respawn_timer = PLAYER_RESPAWN_SECONDS
                    if not asteroid.alive():
                        continue
                    for shot in list(shots):
                        if asteroid.collides_with(shot):
                            log_event("asteroid_shot")
                            play("asteroid")
                            score += asteroid.score(ASTEROID_MIN_RADIUS)
                            shot.kill()
                            asteroid.split()
                            break
                if state == PLAYING and not player_alive and lives > 0:
                    respawn_timer -= dt
                    if respawn_timer <= 0 and player is not None:
                        player.respawn(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
                        player.add(updatable, drawable)
                        player_alive = True

            for obj in drawable:
                obj.draw(game_surface)
            score_surface = font.render(f"Score  {score}", True, "white")
            lives_surface = font.render(f"Lives  {lives}", True, "white")
            game_surface.blit(score_surface, (16, 12))
            game_surface.blit(lives_surface, (16, 44))
            if not player_alive and lives > 0 and state == PLAYING:
                wait = font.render(f"Respawn in {max(respawn_timer, 0):.0f}", True, "white")
                game_surface.blit(wait, wait.get_rect(center=(SCREEN_WIDTH // 2, 48)))
            touch.draw(game_surface)
            stats["score"] = score
            stats["max_shots"] = max(stats["max_shots"], len(shots))
            stats["max_asteroids"] = max(stats["max_asteroids"], len(asteroids))
            if player is not None:
                stats["max_abs_rotation"] = max(stats["max_abs_rotation"], abs(player.rotation))
                if abs(player.position.x - SCREEN_WIDTH / 2) > 5 or abs(player.position.y - SCREEN_HEIGHT / 2) > 5:
                    stats["moved"] = True

        elif state == GAME_OVER:
            if not escaped:
                for event in events:
                    if event.type != pygame.KEYDOWN:
                        continue
                    if event.key == pygame.K_RETURN:
                        if qualifies:
                            menu.leaderboard.add_score(initials or "PLY", score)
                        state = MENU
                    elif event.key == pygame.K_BACKSPACE:
                        initials = initials[:-1]
                    elif event.unicode and event.unicode.isalnum() and len(initials) < 3:
                        initials += event.unicode.upper()
            if state == GAME_OVER:
                _draw_game_over(game_surface, font, big_font, score, initials, qualifies)

        present(screen, game_surface, dest)
        if frame == 3:
            _save_surface(screen, "ASTRO_MENU_SHOT")
        # Keep a mid-run frame so a later game-over screen does not replace the action shot.
        if frame == 200 or (max_frames and frame >= max_frames and state == PLAYING):
            _save_surface(screen, "ASTRO_SCREENSHOT")
        pygame.display.flip()

        if fast:
            dt = 1 / 60
        else:
            dt = clock.tick(60) / 1000
        if max_frames and frame >= max_frames:
            return stats


if __name__ == "__main__":
    main()
