import os
import random

import pygame
from asteroid import Asteroid
from asteroidfield import AsteroidField, nudge_spawn_rocks, spawn_blocked
from audio import init as init_audio
from audio import pause_beam
from audio import play
from audio import resume_beam
from audio import set_output
from audio import stop_beam
from backgrounds import BackgroundField
from constants import (
    ASTEROID_MIN_RADIUS,
    COLOR_BG,
    COLOR_BEAM_READY,
    COLOR_BEAM_WAIT,
    COLOR_EXPLOSION,
    COLOR_HUD,
    COLOR_TEXT_DIM,
    PLAYER_RESPAWN_SECONDS,
    RESPAWN_READY_SECONDS,
    RESPAWN_SAFE_RADIUS,
    RESPAWN_SPAWN_GUARD_SECONDS,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
)
from controls import TouchController
from difficulty import apply_to_field, difficulty_rules
from game_over import GameOverScreen
from haptics import pulse as haptic_pulse
from holiday_event import draw_play as draw_holiday_play
from holiday_event import draw_ui as draw_holiday_ui
from holiday_event import game_over_button_rects
from holiday_event import menu_button_rects
from holiday_event import options_button_rects
from holiday_event import pause_ui_rects
from holiday_event import reset as reset_holiday
from holiday_event import update_play as update_holiday_play
from holiday_event import update_ui as update_holiday_ui
from logger import log_event, log_state
from main_menu import MainMenu, load_font, main_menu_rects
from options_menu import OptionsMenu
from pause_menu import PauseMenu, draw_pause_button, is_pause_key, pause_button_pressed
from player import Player
from shot import Shot
from viewport import ScreenScaler, logical_to_screen, open_window

MENU = "MENU"
OPTIONS = "OPTIONS"
PLAYING = "PLAYING"
SCORES = "SCORES"
GAME_OVER = "GAME_OVER"
# Options uses this when it was opened from the pause overlay, not the title screen.
PAUSE = "PAUSE"


def is_android_device() -> bool:
    # python-for-android sets ANDROID_ARGUMENT. A space in that name is not the real variable.
    return "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ


def begin_round(updatable, drawable, shots, asteroids, difficulty="medium"):
    """Build a fresh board. Containers have to be real groups before the sprites are created."""
    stop_beam()
    updatable.empty()
    drawable.empty()
    shots.empty()
    asteroids.empty()
    Player.containers = (updatable, drawable)
    Shot.containers = (shots, updatable, drawable)
    Asteroid.containers = (asteroids, updatable, drawable)
    AsteroidField.containers = updatable
    player = Player(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
    field = AsteroidField()
    apply_to_field(field, difficulty)
    reset_holiday()
    return player


def make_window():
    return open_window(android=is_android_device())


def _post_pause_test_events(frame, state):
    """Optional pause/resume keys for tests and screenshots. Off in a normal launch."""
    pause_at = int(os.environ.get("ASTRO_PAUSE_FRAME", "0") or "0")
    resume_at = int(os.environ.get("ASTRO_RESUME_FRAME", "0") or "0")
    if state != PLAYING:
        return
    if pause_at and frame == pause_at:
        pygame.event.post(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode="", scancode=0)
        )
    if resume_at and frame == resume_at:
        pygame.event.post(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p, mod=0, unicode="", scancode=0)
        )


def _post_demo_events(frame, state, scaler):
    """Drive a headless run. Off unless ASTRO_DEMO=1, so a normal launch is unchanged.

    Posted key events show up in the queue but do not flip pygame.key.get_pressed()
    on this pygame build, so the demo uses the same mouse and finger events the
    on-screen controls already understand. A real keyboard still uses get_pressed.
    Pointer posts are converted into window pixels so a scaled window still hits.
    """
    if os.environ.get("ASTRO_DEMO") != "1":
        return
    if state == MENU and frame == 8:
        play_button = logical_to_screen(main_menu_rects()["play"].center, scaler.dest)
        pygame.event.post(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(int(play_button[0]), int(play_button[1])), button=1)
        )
    if state == PLAYING and frame == 12:
        # Near the rim of the large stick: up and to the right, so thrust is strong.
        stick = logical_to_screen((230, SCREEN_HEIGHT - 250), scaler.dest)
        pygame.event.post(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(int(stick[0]), int(stick[1])), button=1)
        )
        fire = logical_to_screen((SCREEN_WIDTH - 250, SCREEN_HEIGHT - 120), scaler.dest)
        window_w, window_h = scaler.window_size
        pygame.event.post(
            pygame.event.Event(
                pygame.FINGERDOWN,
                finger_id=1,
                x=fire[0] / window_w,
                y=fire[1] / window_h,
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


def simulation_dt(paused, frame_dt):
    """Seconds the round should advance this frame.

    The window clock still ticks while paused, so frame_dt stays a normal
    1/60. Returning 0 here freezes ships, rocks, shots, and timers. Resume
    then uses the next real frame, not the time spent sitting in the menu.
    """
    if paused:
        return 0.0
    return frame_dt


def hold_round_audio():
    """Pause the beam tone so it does not play over the pause or title screen."""
    pause_beam()


def release_round_audio(player):
    """Unpause the beam if it is still firing. Otherwise make sure it is silent."""
    if player is not None and getattr(player, "beam_timer", 0) > 0:
        resume_beam()
    else:
        stop_beam()


def _background_event(event) -> bool:
    names = ("APP_WILLENTERBACKGROUND", "APP_DIDENTERBACKGROUND")
    return any(event.type == getattr(pygame, name) for name in names if hasattr(pygame, name))


def _foreground_event(event) -> bool:
    names = ("APP_WILLENTERFOREGROUND", "APP_DIDENTERFOREGROUND")
    return any(event.type == getattr(pygame, name) for name in names if hasattr(pygame, name))


def _spawn_explosion(explosions, pos, radius=16):
    explosions.append({"pos": pygame.Vector2(pos), "life": 0.35, "max": 0.35, "radius": 16})
    from holiday_event import is_enabled, spawn_ice_shatter

    if is_enabled():
        spawn_ice_shatter(pos, radius)


def _draw_explosions(surface, explosions):
    from holiday_event import draw_ice_shatter, is_enabled

    # Holiday rocks shatter into ice. The ship still uses its own explosion sound.
    if is_enabled():
        draw_ice_shatter(surface)
        return
    for exp in explosions:
        # Life counts down, so the ring grows as the burst fades. No full-screen veil.
        grown = exp["radius"] * (1.4 + (1.0 - exp["life"] / exp["max"]))
        pygame.draw.circle(surface, COLOR_EXPLOSION, exp["pos"], max(2, int(grown)), 2)


def format_fps(fps, frame_ms):
    """Achieved rate, plus how long the last frame took to draw.

    The milliseconds are work time, not the pause that holds the game at 60.
    A phone that is keeping up still shows a small ms number next to 60 FPS.
    """
    # pygame's clock reports whole milliseconds, so a very fast frame would read 0.
    timing = f"{int(frame_ms)} ms" if frame_ms >= 1 else "<1 ms"
    return f"{int(fps)} FPS  {timing}"


def _draw_hud(surface, font, score, lives, player, difficulty):
    tag = difficulty_rules(difficulty)["label"]
    score_surface = font.render(f"Score  {score}  {tag}", True, COLOR_HUD)
    lives_surface = font.render(f"Lives  {lives}", True, COLOR_HUD)
    surface.blit(score_surface, (16, 12))
    surface.blit(lives_surface, (16, 44))
    if player is None:
        return
    if player.beam_timer > 0:
        label, color = "BEAM ON", COLOR_BEAM_READY
    elif player.beam_is_ready(score):
        label, color = "BEAM READY", COLOR_BEAM_READY
    else:
        label, color = f"BEAM {player.beam_mark}", COLOR_BEAM_WAIT
    beam_text = font.render(label, True, color)
    surface.blit(beam_text, beam_text.get_rect(topright=(SCREEN_WIDTH - 16, 12)))
    bar = pygame.Rect(SCREEN_WIDTH - 116, 48, 100, 8)
    pygame.draw.rect(surface, COLOR_BEAM_WAIT, bar, 1)
    fill = bar.inflate(0, 0)
    fill.width = int(100 * player.beam_progress(score))
    if fill.width > 0:
        pygame.draw.rect(surface, COLOR_BEAM_READY, fill)


def _field(updatable):
    for sprite in updatable:
        if isinstance(sprite, AsteroidField):
            return sprite
    return None


def _award_split(asteroid, score):
    play("asteroid")
    log_event("asteroid_shot")
    return score + asteroid.score(ASTEROID_MIN_RADIUS)


def apply_beam(player, asteroids, explosions, score):
    """Erase every rock the live beam touches. Called each frame the beam is on.

    Rocks are removed whole. They do not split into smaller ones.
    """
    if player is None or player.beam_timer <= 0:
        return score
    for asteroid in list(asteroids):
        if not asteroid.alive():
            continue
        if not player.beam_hits(asteroid):
            continue
        score += asteroid.score(ASTEROID_MIN_RADIUS)
        play("asteroid")
        log_event("asteroid_beam")
        _spawn_explosion(explosions, asteroid.position, asteroid.radius)
        asteroid.kill()
    return score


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
    scaler = ScreenScaler(screen.get_size())
    game_surface = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    clock = pygame.time.Clock()
    menu = MainMenu()
    options = OptionsMenu(menu)
    game_over = GameOverScreen(load_font(28, bold=True), load_font(64, bold=True), menu.font_button)
    pause_menu = PauseMenu()
    touch = TouchController()
    backgrounds = BackgroundField()
    font = load_font(28, bold=True)
    explosions = []
    shake_left = 0.0
    set_output(menu.sfx_volume, menu.muted)

    updatable = pygame.sprite.Group()
    drawable = pygame.sprite.Group()
    shots = pygame.sprite.Group()
    asteroids = pygame.sprite.Group()

    state = MENU
    player = None
    score = 0
    lives = difficulty_rules(menu.difficulty)["lives"]
    respawn_timer = 0.0
    respawn_hold = 0.0
    player_alive = False
    paused = False
    options_from_pause = False
    frozen_frame = None
    fullscreen = is_android_device()
    windowed_size = scaler.window_size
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
        scaler.sync_from_window(screen)
        _post_demo_events(frame, state, scaler)
        _post_pause_test_events(frame, state)
        events = pygame.event.get()

        quit_game = False
        escaped = False
        pause_key = False
        # The same Esc or click that opened pause must not also close it.
        skip_pause_handle = False
        for event in events:
            if event.type == pygame.QUIT:
                quit_game = True
            elif not is_android_device() and not fullscreen and scaler.note_resize(event):
                # pygame 2 already resized the surface. Recreate it only when the
                # live size lagged behind the event, which still happens on some
                # Windows and WSL builds.
                if screen.get_size() != scaler.window_size:
                    screen = open_window(windowed_size=scaler.window_size)
                scaler.sync_from_window(screen)
                windowed_size = scaler.window_size
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11 and not is_android_device():
                fullscreen = not fullscreen
                if fullscreen:
                    windowed_size = screen.get_size()
                    screen = open_window(fullscreen=True)
                else:
                    screen = open_window(windowed_size=windowed_size)
                scaler.sync_from_window(screen)
            elif _background_event(event):
                # Phone went to the background. Freeze the round and hold the beam.
                if state == PLAYING:
                    paused = True
                    frozen_frame = None
                    pause_menu.reset()
                    skip_pause_handle = True
                    hold_round_audio()
                    play("pause_open")
            elif _foreground_event(event):
                # Stay paused so the round does not jump the moment the phone wakes.
                pass
            elif is_pause_key(event) and state == PLAYING:
                pause_key = True
            elif _back_key(event):
                escaped = True
        if quit_game:
            return stats

        scaler.sync_from_window(screen)
        dest = scaler.dest
        window_size = scaler.window_size

        if state == PLAYING and not paused:
            if pause_key or pause_button_pressed(events, window_size, dest):
                paused = True
                frozen_frame = None
                pause_menu.reset()
                touch.clear()
                hold_round_audio()
                play("pause_open")
                pause_key = False
                skip_pause_handle = True

        if escaped and state != GAME_OVER and state != PLAYING:
            # Game over handles Back itself so a high score can still be saved.
            # Play uses Esc as pause, so it never falls through to the title screen.
            if state == MENU:
                return stats
            if state == OPTIONS:
                options.confirm_reset = False
                options._layout()
                set_output(menu.sfx_volume, menu.muted)
                if options_from_pause:
                    options.leave_to = MENU
                    options_from_pause = False
                    state = PLAYING
                    paused = True
                    skip_pause_handle = True
                    escaped = False
                else:
                    state = MENU
            else:
                state = MENU
            touch.clear()

        # While paused, draw with dt 0 so the stars and explosions stay still too.
        draw_dt = simulation_dt(state == PLAYING and paused, dt)
        try:
            backgrounds.draw(game_surface, menu.background_id, menu.twinkle, draw_dt)
        except pygame.error:
            game_surface.fill(COLOR_BG)
        if not (state == PLAYING and paused):
            for exp in explosions:
                exp["life"] -= dt
            explosions[:] = [exp for exp in explosions if exp["life"] > 0]
            from holiday_event import update_ice_shatter

            update_ice_shatter(dt)

        if state == MENU:
            if not escaped:
                choice = menu.process_events(events, window_size, dest)
                if choice == PLAYING:
                    player = begin_round(updatable, drawable, shots, asteroids, menu.difficulty)
                    score = 0
                    lives = difficulty_rules(menu.difficulty)["lives"]
                    respawn_timer = 0.0
                    player_alive = True
                    explosions.clear()
                    touch.clear()
                    paused = False
                    frozen_frame = None
                    state = PLAYING
                elif choice == SCORES:
                    state = SCORES
                elif choice == OPTIONS:
                    options.leave_to = MENU
                    options_from_pause = False
                    state = OPTIONS
            if state == MENU:
                update_holiday_play(dt)
                update_holiday_ui(dt, menu_button_rects(menu))
                draw_holiday_play(game_surface)
                menu.draw(game_surface)
                draw_holiday_ui(game_surface)

        elif state == OPTIONS:
            if not escaped:
                choice = options.handle(events, window_size, dest, escaped=False)
                if choice in (MENU, PAUSE):
                    set_output(menu.sfx_volume, menu.muted)
                    if choice == PAUSE or options_from_pause:
                        options.leave_to = MENU
                        options_from_pause = False
                        state = PLAYING
                        paused = True
                        skip_pause_handle = True
                    else:
                        state = MENU
            if state == OPTIONS:
                update_holiday_play(dt)
                update_holiday_ui(dt, options_button_rects(options))
                draw_holiday_play(game_surface)
                options.draw(game_surface)
                draw_holiday_ui(game_surface)

        elif state == SCORES:
            if not escaped:
                for event in events:
                    if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        state = MENU
                    elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                        state = MENU
            if state == SCORES:
                update_holiday_play(dt)
                draw_holiday_play(game_surface)
                menu.draw_scores(game_surface)

        elif state == PLAYING:
            sim_dt = simulation_dt(paused, dt)
            if paused:
                action = None if skip_pause_handle else pause_menu.handle(events, window_size, dest)
                if action == "resume":
                    paused = False
                    frozen_frame = None
                    touch.clear()
                    release_round_audio(player)
                    play("pause_close")
                elif action == "restart":
                    player = begin_round(updatable, drawable, shots, asteroids, menu.difficulty)
                    score = 0
                    lives = difficulty_rules(menu.difficulty)["lives"]
                    respawn_timer = 0.0
                    respawn_hold = 0.0
                    player_alive = True
                    explosions.clear()
                    shake_left = 0.0
                    touch.clear()
                    paused = False
                    frozen_frame = None
                    stop_beam()
                elif action == "options":
                    options.leave_to = PAUSE
                    options.confirm_reset = False
                    options._layout()
                    options_from_pause = True
                    state = OPTIONS
                elif action == "menu":
                    updatable.empty()
                    drawable.empty()
                    shots.empty()
                    asteroids.empty()
                    explosions.clear()
                    player = None
                    player_alive = False
                    touch.clear()
                    stop_beam()
                    paused = False
                    frozen_frame = None
                    state = MENU
            else:
                touch.set_style(menu.control_style)
                touch.set_joy_size(menu.joy_size)
                signals = touch.process_events(events, window_size, dest, dt)
                if player_alive and player is not None:
                    player.touch = signals
                    player.fire_mode = menu.fire_mode
                    player.stick_mode = menu.stick_mode
                    player.score = score
                field = _field(updatable)
                if field is not None and player is not None and player_alive:
                    field.guard_position = player.position
                updatable.update(sim_dt)
                hit_player = False
                for asteroid in list(asteroids):
                    if (
                        player_alive
                        and not hit_player
                        and player is not None
                        and not player.invincible
                        and player.overlaps(asteroid)
                    ):
                        hit_player = True
                        play("explosion")
                        if menu.haptics:
                            haptic_pulse(50)
                        if menu.screen_shake:
                            shake_left = 0.22
                        lives -= 1
                        log_event("player_hit", lives=lives, score=score)
                        player.kill()
                        stop_beam()
                        player_alive = False
                        if lives <= 0:
                            log_event("game_over", score=score)
                            qualifies = menu.leaderboard.is_high_score(score)
                            game_over.begin(score, qualifies)
                            stop_beam()
                            state = GAME_OVER
                        else:
                            respawn_timer = PLAYER_RESPAWN_SECONDS
                            respawn_hold = 0.0
                    if not asteroid.alive():
                        continue
                    for shot in list(shots):
                        if asteroid.collides_with(shot):
                            score = _award_split(asteroid, score)
                            _spawn_explosion(explosions, asteroid.position, asteroid.radius)
                            if menu.screen_shake:
                                shake_left = 0.12
                            shot.kill()
                            asteroid.split()
                            break
                if state == PLAYING and player is not None and player.beam_timer > 0:
                    score = apply_beam(player, asteroids, explosions, score)
                    player.score = score
                if state == PLAYING and not player_alive and lives > 0 and player is not None:
                    center = pygame.Vector2(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
                    if respawn_timer > 0:
                        respawn_timer -= sim_dt
                    else:
                        if spawn_blocked(asteroids, center, RESPAWN_SAFE_RADIUS):
                            nudge_spawn_rocks(asteroids, center, sim_dt)
                        clear = not spawn_blocked(asteroids, center, RESPAWN_SAFE_RADIUS)
                        respawn_hold += sim_dt
                        if clear or respawn_hold >= RESPAWN_READY_SECONDS:
                            player.respawn(center.x, center.y)
                            player.add(updatable, drawable)
                            player_alive = True
                            respawn_hold = 0.0
                            field = _field(updatable)
                            if field is not None:
                                field.guard_timer = RESPAWN_SPAWN_GUARD_SECONDS
                                field.guard_position = pygame.Vector2(center)

            if state == PLAYING:
                # After the first paused draw, reuse that picture so flames and stars stay still.
                if paused and frozen_frame is not None:
                    game_surface.blit(frozen_frame, (0, 0))
                else:
                    for obj in drawable:
                        obj.draw(game_surface)
                    _draw_explosions(game_surface, explosions)
                    # Snow sits over the rocks and under the HUD, so scores stay crisp.
                    update_holiday_play(sim_dt, asteroids)
                    draw_holiday_play(game_surface)
                    if shake_left > 0 and menu.screen_shake and not paused:
                        shake_left = max(0.0, shake_left - dt)
                        ox = random.randint(-5, 5)
                        oy = random.randint(-4, 4)
                        snapped = game_surface.copy()
                        backgrounds.draw(game_surface, menu.background_id, menu.twinkle, 0.0)
                        game_surface.blit(snapped, (ox, oy))
                    elif not paused:
                        shake_left = 0.0
                    _draw_hud(game_surface, font, score, lives, player, menu.difficulty)
                    if menu.show_fps:
                        fps_text = font.render(format_fps(clock.get_fps(), clock.get_rawtime()), True, COLOR_TEXT_DIM)
                        game_surface.blit(fps_text, fps_text.get_rect(midtop=(SCREEN_WIDTH // 2, 8)))
                    if not player_alive and lives > 0 and state == PLAYING:
                        if respawn_timer > 0:
                            cue = f"Respawn in {max(respawn_timer, 0):.0f}"
                        else:
                            cue = "READY"
                        wait = font.render(cue, True, COLOR_HUD)
                        game_surface.blit(wait, wait.get_rect(center=(SCREEN_WIDTH // 2, 48)))
                    touch.draw(game_surface)
                    draw_pause_button(game_surface, pause_menu.font_hud)
                    if paused:
                        frozen_frame = game_surface.copy()
                if paused and state == PLAYING:
                    pause_menu.draw(game_surface)
                    # Pause-menu flakes keep drifting even though the round is frozen.
                    update_holiday_ui(dt, pause_ui_rects(pause_menu))
                    draw_holiday_ui(game_surface)
            stats["score"] = score
            stats["max_shots"] = max(stats["max_shots"], len(shots))
            stats["max_asteroids"] = max(stats["max_asteroids"], len(asteroids))
            if player is not None:
                stats["max_abs_rotation"] = max(stats["max_abs_rotation"], abs(player.rotation))
                if abs(player.position.x - SCREEN_WIDTH / 2) > 5 or abs(player.position.y - SCREEN_HEIGHT / 2) > 5:
                    stats["moved"] = True

        elif state == GAME_OVER:
            # Touch, Enter, Escape, and the Android back key can all leave.
            # Nothing here waits on a keyboard that a phone does not have.
            action = game_over.handle(events, window_size, dest, escaped=escaped)
            if action in ("menu", "again"):
                if game_over.qualifies and not game_over.saved:
                    menu.leaderboard.add_score(
                        game_over.name_to_save(), score, menu.difficulty
                    )
                    game_over.saved = True
                if action == "again":
                    player = begin_round(updatable, drawable, shots, asteroids, menu.difficulty)
                    score = 0
                    lives = difficulty_rules(menu.difficulty)["lives"]
                    respawn_timer = 0.0
                    player_alive = True
                    explosions.clear()
                    touch.clear()
                    paused = False
                    frozen_frame = None
                    state = PLAYING
                else:
                    updatable.empty()
                    drawable.empty()
                    shots.empty()
                    asteroids.empty()
                    explosions.clear()
                    player = None
                    player_alive = False
                    touch.clear()
                    stop_beam()
                    state = MENU
            if state == GAME_OVER:
                update_holiday_play(dt)
                update_holiday_ui(dt, game_over_button_rects(game_over))
                draw_holiday_play(game_surface)
                game_over.draw(game_surface)
                draw_holiday_ui(game_surface)

        scaler.present(screen, game_surface)
        if frame == 3:
            _save_surface(screen, "ASTRO_MENU_SHOT")
        # Keep a mid-run frame so a later game-over screen does not replace the action shot.
        if frame == 200 or (max_frames and frame >= max_frames and state == PLAYING):
            _save_surface(screen, "ASTRO_SCREENSHOT")
        if paused and state == PLAYING:
            _save_surface(screen, "ASTRO_PAUSE_SHOT")
        pygame.display.flip()

        if fast:
            dt = 1 / 60
        else:
            dt = clock.tick(60) / 1000
        if max_frames and frame >= max_frames:
            return stats


if __name__ == "__main__":
    main()
