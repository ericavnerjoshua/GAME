import math
import random

import pygame


WIDTH, HEIGHT = 1000, 700
GROUND_Y = 470
GRID_STEP = 2.0
CHUNK_WIDTH = 32.0
CHUNK_DEPTH = 28.0
VISIBLE_CHUNKS = 2


class Vehicle:
    def __init__(self):
        self.position = [0.0, 0.0]
        self.velocity = [0.0, 0.0]
        self.heading = -math.pi / 2.0

    @property
    def speed(self):
        return math.hypot(*self.velocity)

    def forward_vector(self):
        return [math.cos(self.heading), math.sin(self.heading)]

    def right_vector(self):
        forward = self.forward_vector()
        return [-forward[1], forward[0]]


class DriftCar(Vehicle):
    def __init__(self):
        super().__init__()
        self.drift_threshold = math.radians(10.0)
        self.slip_angle = 0.0

    def is_drifting(self, handbrake_active=False):
        return handbrake_active or abs(self.slip_angle) > self.drift_threshold


class Sandbox:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Tilted Bird's-Eye Sandbox")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 28)
        self.running = True
        self.car = DriftCar()
        self.chunks = {}
        self.move_speed = 20.0
        self.nitrous_multiplier = 2.4
        self.acceleration = 25.0
        self.reverse_acceleration = 12.0
        self.turn_speed = 2.8
        self.normal_grip = 0.92
        self.drift_grip = 0.78
        self.gear = 1
        self.max_gear = 6
        self.rpm = 950.0
        self.max_rpm = 8000.0
        self.speedometer_max = 240.0
        self.shift_timer = 0.0
        self.shift_cut_timer = 0.0
        self.camera = [0.0, 0.0]
        self.camera_heading = self.heading
        self.camera_shake = [0, 0]
        self.effect_time = 0.0
        self.trail = []
        self.trail_timer = 0.0
        self.skid_marks = []
        self.previous_wheels = None
        self.keys = set()

    @property
    def player(self):
        return self.car.position

    @player.setter
    def player(self, value):
        self.car.position = value

    @property
    def velocity(self):
        return self.car.velocity

    @velocity.setter
    def velocity(self, value):
        self.car.velocity = value

    @property
    def heading(self):
        return self.car.heading

    @heading.setter
    def heading(self, value):
        self.car.heading = value

    @property
    def slip_angle(self):
        return self.car.slip_angle

    @slip_angle.setter
    def slip_angle(self, value):
        self.car.slip_angle = value

    @property
    def drift_threshold(self):
        return self.car.drift_threshold

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False
                else:
                    self.keys.add(event.key)
            elif event.type == pygame.KEYUP:
                self.keys.discard(event.key)

    def update(self, dt):
        self.effect_time += dt
        steer_input = int(pygame.K_d in self.keys) - int(pygame.K_a in self.keys)
        throttle_input = int(pygame.K_w in self.keys) - int(pygame.K_s in self.keys)
        handbrake_active = pygame.K_SPACE in self.keys
        nitrous_active = pygame.K_LSHIFT in self.keys or pygame.K_RSHIFT in self.keys
        speed_multiplier = self.nitrous_multiplier if nitrous_active else 1.0
        self.shift_cut_timer = max(0.0, self.shift_cut_timer - dt)

        forward = self.car.forward_vector()
        right = self.car.right_vector()
        forward_velocity = self.velocity[0] * forward[0] + self.velocity[1] * forward[1]
        sideways_velocity = self.velocity[0] * right[0] + self.velocity[1] * right[1]
        speed = self.car.speed

        if speed > 0.2:
            steering_direction = 1.0 if forward_velocity >= 0.0 else -1.0
            self.heading += steer_input * self.turn_speed * steering_direction * min(speed / self.move_speed, 1.0) * dt
            forward = [math.cos(self.heading), math.sin(self.heading)]
            right = [-forward[1], forward[0]]
            forward_velocity = self.velocity[0] * forward[0] + self.velocity[1] * forward[1]
            sideways_velocity = self.velocity[0] * right[0] + self.velocity[1] * right[1]

        grip = self.drift_grip if handbrake_active or abs(self.slip_angle) > self.drift_threshold else self.normal_grip
        grip_per_second = grip ** (dt * 60.0)
        sideways_velocity *= grip_per_second
        gear_force = max(0.52, 1.18 - self.gear * 0.105)
        shift_force = 0.18 if self.shift_cut_timer > 0.0 else 1.0
        forward_velocity += throttle_input * self.acceleration * gear_force * speed_multiplier * shift_force * dt
        if throttle_input < 0:
            forward_velocity -= self.reverse_acceleration * dt
        if throttle_input == 0:
            forward_velocity *= 0.985 ** (dt * 60.0)

        drift_force = steer_input * abs(forward_velocity) * (1.0 - grip) * 0.35
        sideways_velocity += drift_force * dt
        self.velocity[0] = forward[0] * forward_velocity + right[0] * sideways_velocity
        self.velocity[1] = forward[1] * forward_velocity + right[1] * sideways_velocity
        self.slip_angle = math.atan2(sideways_velocity, max(abs(forward_velocity), 0.01))
        self.update_engine(dt, forward_velocity, throttle_input, nitrous_active)
        self.player[0] += self.velocity[0] * dt
        self.player[1] += self.velocity[1] * dt

        self.generate_chunks()
        self.update_skid_marks(dt, handbrake_active)

        follow = min(dt * 6.0, 1.0)
        look_ahead = min(speed * 0.12, 2.8)
        camera_distance = 4.5
        camera_target = [
            self.player[0] - math.cos(self.heading) * camera_distance,
            self.player[1] - math.sin(self.heading) * camera_distance,
        ]
        if speed:
            camera_target[0] += self.velocity[0] / speed * look_ahead
            camera_target[1] += self.velocity[1] / speed * look_ahead
        self.camera[0] += (camera_target[0] - self.camera[0]) * follow
        self.camera[1] += (camera_target[1] - self.camera[1]) * follow
        heading_difference = (self.heading - self.camera_heading + math.pi) % (2.0 * math.pi) - math.pi
        self.camera_heading += heading_difference * min(dt * 5.0, 1.0)

        self.trail_timer -= dt
        self.trail = [(x, z, life - dt) for x, z, life in self.trail if life - dt > 0.0]
        if speed > 0.8 and self.trail_timer <= 0.0:
            self.trail.append((self.player[0], self.player[1], 0.75))
            self.trail_timer = max(0.018, 0.07 - speed * 0.0015)

    def update_engine(self, dt, forward_velocity, throttle_input, nitrous_active):
        self.shift_timer = max(0.0, self.shift_timer - dt)
        speed_ratio = min(abs(forward_velocity) / (self.move_speed * self.nitrous_multiplier), 1.0)
        gear_ratio = 1.0 / (0.55 + self.gear * 0.18)
        throttle_rpm = 1500.0 if throttle_input else 0.0
        target_rpm = 950.0 + speed_ratio * 6100.0 * gear_ratio + throttle_rpm
        if nitrous_active:
            target_rpm += 500.0
        self.rpm += (target_rpm - self.rpm) * min(dt * 9.0, 1.0)

        if self.shift_timer <= 0.0 and self.rpm > 7600.0 and self.gear < self.max_gear:
            self.gear += 1
            self.rpm = 3600.0
            self.shift_timer = 0.65
            self.shift_cut_timer = 0.18
        elif self.shift_timer <= 0.0 and self.rpm < 1800.0 and self.gear > 1 and abs(forward_velocity) > 2.0:
            self.gear -= 1
            self.rpm = 4300.0
            self.shift_timer = 0.45
            self.shift_cut_timer = 0.12

    def generate_chunks(self, position=None):
        reference = self.player if position is None else position
        chunk_x = math.floor(reference[0] / CHUNK_WIDTH)
        chunk_z = math.floor(reference[1] / CHUNK_DEPTH)
        for offset_x in range(-VISIBLE_CHUNKS, VISIBLE_CHUNKS + 1):
            for offset_z in range(-VISIBLE_CHUNKS, VISIBLE_CHUNKS + 1):
                key = (chunk_x + offset_x, chunk_z + offset_z)
                if key not in self.chunks:
                    random.seed(key[0] * 92821 + key[1] * 68917)
                    self.chunks[key] = {
                        "stripe_offset": random.uniform(0.0, 2.0),
                        "accent": random.choice([(82, 142, 91), (78, 136, 87), (88, 146, 92)]),
                    }

    def get_wheel_positions(self):
        forward = self.car.forward_vector()
        right = self.car.right_vector()
        wheels = []
        for side in (-0.58, 0.58):
            wheels.append((
                self.player[0] + right[0] * side - forward[0] * 0.72,
                self.player[1] + right[1] * side - forward[1] * 0.72,
            ))
        return wheels

    def update_skid_marks(self, dt, handbrake_active):
        self.skid_marks = [
            (start, end, life - dt)
            for start, end, life in self.skid_marks
            if life - dt > 0.0
        ][-900:]
        wheels = self.get_wheel_positions()
        drifting = self.car.speed > 2.0 and self.car.is_drifting(handbrake_active)
        if drifting and self.previous_wheels is not None:
            for previous, wheel in zip(self.previous_wheels, wheels):
                self.skid_marks.append((previous, wheel, 8.0))
        self.previous_wheels = wheels

    def project(self, point, height=0.0):
        world_x, world_z = point
        relative_x = world_x - self.camera[0]
        relative_z = world_z - self.camera[1]
        view_angle = -self.camera_heading - math.pi / 2.0
        view_cos = math.cos(view_angle)
        view_sin = math.sin(view_angle)
        rotated_x = relative_x * view_cos - relative_z * view_sin
        rotated_z = relative_x * view_sin + relative_z * view_cos
        scale_x = 31.0
        scale_z = 11.5
        return (
            int(WIDTH / 2 + rotated_x * scale_x + self.camera_shake[0]),
            int(GROUND_Y + rotated_z * scale_z - height * 36.0 + self.camera_shake[1]),
        )

    def draw_trail(self):
        speed = math.hypot(*self.velocity)
        speed_ratio = min(speed / (self.move_speed * self.nitrous_multiplier), 1.0)
        for index in range(len(self.trail) - 1):
            first = self.trail[index]
            second = self.trail[index + 1]
            start = self.project((first[0], first[1]), 0.03)
            end = self.project((second[0], second[1]), 0.03)
            life = min(first[2], second[2]) / 0.75
            color = (70 + int(150 * speed_ratio), 215, 245)
            width = max(2, int(3 + 9 * life * speed_ratio))
            pygame.draw.line(self.screen, color, start, end, width)

    def draw_speed_streaks(self):
        speed = math.hypot(*self.velocity)
        intensity = min(speed / (self.move_speed * self.nitrous_multiplier), 1.0)
        if intensity < 0.08:
            return
        color = (130, 220, 245)
        count = int(4 + intensity * 12)
        random.seed(7)
        for index in range(count):
            y = 90 + random.randint(0, HEIGHT - 180)
            side = -1 if index % 2 else 1
            length = int(15 + intensity * 75)
            x = 35 if side < 0 else WIDTH - 35
            pygame.draw.line(self.screen, color, (x, y), (x - side * length, y), 2)

    def draw_ground(self):
        self.generate_chunks(self.camera)
        center_x = math.floor(self.camera[0] / CHUNK_WIDTH)
        center_z = math.floor(self.camera[1] / CHUNK_DEPTH)
        for offset_x in range(-VISIBLE_CHUNKS, VISIBLE_CHUNKS + 1):
            for offset_z in range(-VISIBLE_CHUNKS, VISIBLE_CHUNKS + 1):
                chunk_x = center_x + offset_x
                chunk_z = center_z + offset_z
                left = chunk_x * CHUNK_WIDTH
                top = chunk_z * CHUNK_DEPTH
                corners = [
                    self.project((left, top)),
                    self.project((left + CHUNK_WIDTH, top)),
                    self.project((left + CHUNK_WIDTH, top + CHUNK_DEPTH)),
                    self.project((left, top + CHUNK_DEPTH)),
                ]
                chunk = self.chunks[(chunk_x, chunk_z)]
                pygame.draw.polygon(self.screen, chunk["accent"], corners)
                pygame.draw.lines(self.screen, (37, 74, 51), True, corners, 3)
                for grid_x in range(2, int(CHUNK_WIDTH), int(GRID_STEP)):
                    pygame.draw.line(
                        self.screen,
                        (99, 164, 104),
                        self.project((left + grid_x, top)),
                        self.project((left + grid_x, top + CHUNK_DEPTH)),
                        1,
                    )
                for grid_z in range(2, int(CHUNK_DEPTH), int(GRID_STEP)):
                    pygame.draw.line(
                        self.screen,
                        (99, 164, 104),
                        self.project((left, top + grid_z)),
                        self.project((left + CHUNK_WIDTH, top + grid_z)),
                        1,
                    )
                stripe_z = top + 4.0 + chunk["stripe_offset"]
                pygame.draw.line(
                    self.screen,
                    (224, 203, 115),
                    self.project((left + 1.0, stripe_z), 0.02),
                    self.project((left + CHUNK_WIDTH - 1.0, stripe_z), 0.02),
                    2,
                )

    def draw_skid_marks(self):
        for start, end, life in self.skid_marks:
            fade = min(life / 2.0, 1.0)
            color = (30 + int(25 * fade), 35 + int(25 * fade), 32 + int(20 * fade))
            pygame.draw.line(self.screen, color, self.project(start, 0.035), self.project(end, 0.035), 5)

    def draw_cube(self):
        x, z = self.player
        half = 0.8
        height = 1.7
        forward = self.car.forward_vector()
        right = self.car.right_vector()

        def local_point(local_x, local_z):
            return (
                x + right[0] * local_x + forward[0] * local_z,
                z + right[1] * local_x + forward[1] * local_z,
            )

        bottom = [
            self.project(local_point(-half, -half)),
            self.project(local_point(half, -half)),
            self.project(local_point(half, half)),
            self.project(local_point(-half, half)),
        ]
        top = [
            self.project(local_point(-half, -half), height),
            self.project(local_point(half, -half), height),
            self.project(local_point(half, half), height),
            self.project(local_point(-half, half), height),
        ]
        pygame.draw.ellipse(self.screen, (38, 70, 45), (bottom[0][0] - 28, bottom[0][1] - 8, 56, 18))
        pygame.draw.polygon(self.screen, (48, 99, 177), [top[0], top[1], bottom[1], bottom[0]])
        pygame.draw.polygon(self.screen, (36, 77, 145), [top[1], top[2], bottom[2], bottom[1]])
        pygame.draw.polygon(self.screen, (66, 128, 209), [top[0], top[1], top[2], top[3]])
        pygame.draw.lines(self.screen, (22, 42, 72), True, bottom, 3)
        pygame.draw.lines(self.screen, (22, 42, 72), True, top, 3)
        for index in range(4):
            pygame.draw.line(self.screen, (22, 42, 72), bottom[index], top[index], 3)

    def draw_target(self):
        target = self.project((
            self.player[0] + math.cos(self.heading) * 2.4,
            self.player[1] + math.sin(self.heading) * 2.4,
        ))
        pygame.draw.circle(self.screen, (235, 45, 55), target, 13)
        pygame.draw.circle(self.screen, (255, 160, 160), target, 13, 3)

    def draw_hud(self):
        nitrous_active = pygame.K_LSHIFT in self.keys or pygame.K_RSHIFT in self.keys
        handbrake_active = pygame.K_SPACE in self.keys
        control_text = "W/S  Throttle    A/D  Steer    SPACE  Handbrake    SHIFT  Boost"
        label = self.font.render(control_text, True, (235, 244, 233))
        self.screen.blit(label, (22, 20))
        speed = math.hypot(*self.velocity)
        speed_color = (255, 224, 115) if nitrous_active else (235, 244, 233)
        drift_label = "DRIFT" if abs(self.slip_angle) > self.drift_threshold or handbrake_active else "GRIP"
        position = self.font.render(
            f"Speed: {speed:.1f}  Slip: {math.degrees(self.slip_angle):.1f} deg  {drift_label}",
            True,
            speed_color,
        )
        self.screen.blit(position, (22, 50))

    def draw_dashboard(self):
        speed = math.hypot(*self.velocity)
        speed_value = speed * 3.6
        panel = pygame.Surface((360, 150), pygame.SRCALPHA)
        pygame.draw.rect(panel, (10, 18, 28, 220), (0, 0, 360, 150), border_radius=12)
        pygame.draw.rect(panel, (90, 117, 132, 210), (0, 0, 360, 150), 2, border_radius=12)

        speed_center = (92, 94)
        rpm_center = (268, 94)
        speed_rect = pygame.Rect(22, 24, 140, 140)
        rpm_rect = pygame.Rect(198, 24, 140, 140)
        for rect in (speed_rect, rpm_rect):
            pygame.draw.arc(panel, (44, 62, 73), rect, math.radians(210), math.radians(330), 12)
        speed_ratio = min(speed_value / self.speedometer_max, 1.0)
        rpm_ratio = min(self.rpm / self.max_rpm, 1.0)
        pygame.draw.arc(panel, (55, 203, 224), speed_rect, math.radians(210), math.radians(210 + 120 * speed_ratio), 12)
        rpm_color = (241, 83, 72) if rpm_ratio > 0.88 else (245, 191, 71)
        pygame.draw.arc(panel, rpm_color, rpm_rect, math.radians(210), math.radians(210 + 120 * rpm_ratio), 12)

        for index in range(7):
            angle = math.radians(210 + index * 20)
            for center, radius in ((speed_center, 58), (rpm_center, 58)):
                inner = (center[0] + math.cos(angle) * (radius - 7), center[1] + math.sin(angle) * (radius - 7))
                outer = (center[0] + math.cos(angle) * radius, center[1] + math.sin(angle) * radius)
                pygame.draw.line(panel, (190, 211, 218), inner, outer, 2)

        speed_text = self.font.render(f"{speed_value:03.0f}", True, (235, 249, 252))
        rpm_text = self.font.render(f"{self.rpm / 1000.0:.1f}", True, rpm_color)
        panel.blit(speed_text, speed_text.get_rect(center=(speed_center[0], 92)))
        panel.blit(rpm_text, rpm_text.get_rect(center=(rpm_center[0], 92)))
        panel.blit(self.font.render("KM/H", True, (143, 174, 184)), (67, 113))
        panel.blit(self.font.render("x1000 RPM", True, (143, 174, 184)), (226, 113))

        gear_text = self.font.render(f"GEAR {self.gear}", True, (245, 245, 220))
        panel.blit(gear_text, gear_text.get_rect(center=(180, 26)))
        for index in range(6):
            light_color = (234, 67, 60) if rpm_ratio > 0.55 + index * 0.07 else (57, 70, 76)
            pygame.draw.circle(panel, light_color, (132 + index * 16, 139), 5)
        self.screen.blit(panel, (WIDTH - 382, HEIGHT - 170))

    def draw(self):
        speed = math.hypot(*self.velocity)
        nitrous_active = pygame.K_LSHIFT in self.keys or pygame.K_RSHIFT in self.keys
        shake = min(speed / (self.move_speed * self.nitrous_multiplier), 1.0) * 4.0 if nitrous_active else 0.0
        self.camera_shake[0] = int(math.sin(self.effect_time * 39.0) * shake)
        self.camera_shake[1] = int(math.cos(self.effect_time * 31.0) * shake * 0.65)
        self.screen.fill((25, 42, 59))
        pygame.draw.rect(self.screen, (91, 143, 173), (0, 0, WIDTH, GROUND_Y - 35))
        pygame.draw.rect(self.screen, (45, 82, 68), (0, GROUND_Y - 35, WIDTH, HEIGHT - GROUND_Y + 35))
        self.draw_ground()
        self.draw_skid_marks()
        self.draw_trail()
        self.draw_target()
        self.draw_cube()
        self.draw_speed_streaks()
        self.draw_hud()
        self.draw_dashboard()
        pygame.display.flip()

    def run(self):
        while self.running:
            dt = min(self.clock.tick(60) / 1000.0, 0.05)
            self.handle_events()
            self.update(dt)
            self.draw()
        pygame.quit()


if __name__ == "__main__":
    Sandbox().run()