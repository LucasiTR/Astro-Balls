import pygame
import sys
import os
import math
import constants
import text_effects

from pygame.constants import K_LEFT, K_UP, QUIT
from pygame.mouse import get_pos

from asteroid import Asteroid
from asteroidfield import AsteroidField
from player import Player
from constants import ASTEROID_MIN_RADIUS, SCREEN_WIDTH, SCREEN_HEIGHT
from shot import Shot

from main_menu import MainMenu
from controls import TouchController
from logger import log_state, log_event

def main():
    print("1. starting main")
    pygame.init()
    print("2. pygame.init done!")
    pygame.font.init()
    print("3. font init done")
    pygame.mixer.init()
    print("4. mixer init done")

    over_surface = font.reader("GAME OVER - Tap screen or press ESC to exit", True, "red")
    screen.blit(over_surface, (constants.SCREEN_WIDTH // 2 - 180, constants.SCREEN_HEIGHT // 2))
    pygame.display.flip()

    FORCE_MOBILE_PREVIEW = False
    IS_MOBILE = "ANDROID ARGUMENT" in os.environ or FORCE_MOBILE_PREVIEW

    if IS_MOBILE and not FORCE_MOBILE_PREVIEW:
        info = pygame.display.Info()
        actual_w = info.current_w
        actual_h = info.current_h
        screen = pygame.display.set_mode((actual_w, actual_h), pygame.FULLSCREEN)
    else:
       actual_w = constants.SCREEN_WIDTH
       actual_h = constants.SCREEN_HEIGHT
       screen = pygame.display.set_mode((actual_w, actual_h))

    SCREEN_WIDTH = actual_w
    SCREEN_HEIGHT = actual_h

    font = pygame.font.Font(None, 26)
    laser_sound = pygame.mixer.Sound("assets/sounds/Laser.wav")
    explosion_sound = pygame.mixer.Sound("assets/sounds/Ship.wav")
    asteroid_sound = pygame.mixer.Sound("assets/sounds/Asteroid.wav")

    clock = pygame.time.Clock()
    menu_screen = MainMenu()
    touch_ctrl = TouchController(constants.SCREEN_HEIGHT, constants.SCREEN_WIDTH)

    current_state = "MAIN MENU"

    updatable = pygame.sprite.Group()
    drawable =  pygame.sprite.Group()
    shots = pygame.sprite.Group()
    asteroids =  pygame.sprite.Group()

    Player.containers = (drawable)
    Shot.containers = (shots, updatable, drawable)
    Asteroid.containers = (asteroids, updatable, drawable)
    AsteroidField.containers = (updatable)
    AsteroidField()

    player = None
    asteroid_field = None
    score = 0
    lives = 3
    respawn_timer = 0.0
    player_alive = False
    dt = 0.0

    print("5. about to enter loop")
    while True:
            print("inside loop, state =", current_state)
            log_state()
            events = pygame.event.get()
            for event in events:
                if event.type == pygame.QUIT:
                    return

            # ====================== MAIN MENU ======================
            if current_state == "MAIN MENU":
                next_state = menu_screen.process_events(events, IS_MOBILE)

                if next_state == "PLAYING" or next_state == "IS PLAYING":
                    updatable.empty()
                    drawable.empty()
                    shots.empty()
                    asteroids.empty()

                    player = Player(constants.SCREEN_WIDTH // 2, constants.SCREEN_HEIGHT // 2)
                    asteroid_field = AsteroidField()
                    score = 0
                    lives = 3
                    respawn_timer = 0.0
                    player_alive = True
                    current_state = "PLAYING"
                elif next_state:
                    current_state = next_state

                screen.fill("black")
                menu_screen.draw(screen)
                pygame.display.flip()
                dt = clock.tick(60) / 1000
                continue   # skip the rest of the loop so the menu isn't overwritten

            # ====================== PLAYING ======================
            elif current_state == "PLAYING":
                signals = None

                if IS_MOBILE:
                    signals = touch_ctrl.process_events(events, constants.SCREEN_WIDTH, constants.SCREEN_HEIGHT)
                    if signals and signals.get("shoot"):
                        laser_sound.play()
                else:
                    keys = pygame.key.get_pressed()
                    mouse_buttons = pygame.mouse.get_pressed()
                    mx, my = pygame.mouse.get_pos()

                    is_shooting = any(e.type == pygame.KEYDOWN and e.key == pygame.K_SPACE for e in events)
                    if is_shooting and player_alive:
                        laser_sound.play()

                    pc_joy_center = (120, constants.SCREEN_HEIGHT - 140)
                    dx = float(mx - pc_joy_center[0])
                    dy = float(my - pc_joy_center[1])
                    distance = math.hypot(dx, dy)
                    is_pc_joystick_engaged = mouse_buttons[0] and distance < 120

                    signals = {
                        "thrust": keys[pygame.K_w] or keys[pygame.K_UP],
                        "shoot": is_shooting,
                        "is_joystick_alive": is_pc_joystick_engaged,
                        "rotation_offset": math.atan2(dx, dy) if is_pc_joystick_engaged else 0.0,
                        "rotate_left": keys[pygame.K_a] or keys[pygame.K_LEFT],
                        "rotate_right": keys[pygame.K_d] or keys[pygame.K_RIGHT],
                    }

                if player_alive and player is not None:
                    player.update(dt, signals)

                updatable.update(dt)

                for asteroid in asteroids:
                    if player_alive and asteroid.collides_with(player):
                        explosion_sound.play()
                        lives -= 1
                        log_event("player_hit")
                        if lives <= 0:
                            print("Game over!")
                            current_state = "MAIN MENU"
                        else:
                            player.kill()
                            player_alive = False
                            respawn_timer = 5.0

                    for shot in shots:
                        if asteroid.collides_with(shot):
                            log_event("asteroid_shot")
                            asteroid_sound.play()
                            score += asteroid.score(ASTEROID_MIN_RADIUS)
                            asteroid.split()
                            shot.kill()

                if not player_alive:
                    respawn_timer -= dt
                    if respawn_timer <= 0:
                        player = Player(constants.SCREEN_WIDTH // 2, constants.SCREEN_HEIGHT // 2)
                        player.respawn(constants.SCREEN_WIDTH // 2, constants.SCREEN_HEIGHT // 2)
                        player_alive = True

                # Draw the game
                screen.fill("black")
                score_surface = font.render(f"Score: {score}", True, "white")
                lives_surface = font.render(f"Lives: {lives}", True, "white")
                screen.blit(score_surface, (10, 10))
                screen.blit(lives_surface, (10, 50))

                for obj in drawable:
                    obj.draw(screen)

                if IS_MOBILE:
                    touch_ctrl.draw_overlay(screen, constants.SCREEN_HEIGHT)

                pygame.display.flip()
                dt = clock.tick(60) / 1000

            # ====================== LEADERBOARD ======================
            elif current_state == "LEADERBOARD":
                for event in events:
                    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                        current_state = "MAIN MENU"
                    elif IS_MOBILE and event.type == pygame.FINGERDOWN:
                        current_state = "MAIN MENU"

                screen.fill("black")
                text = font.render("Leaderboard - Press ESC to return", True, "white")
                screen.blit(text, (constants.SCREEN_WIDTH // 2 - 150, constants.SCREEN_HEIGHT // 2))
                pygame.display.flip()
                dt = clock.tick(60) / 1000
    print(f"Starting Asteroids with pygame version {pygame.version.ver}")
    print(f"Screen width: {SCREEN_WIDTH}\nScreen height: {SCREEN_HEIGHT}")
