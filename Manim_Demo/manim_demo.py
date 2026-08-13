%%manim -qm Orbit
from manim import *
import numpy as np

class Orbit(Scene):
    def construct(self):
        self.camera.background_color = "#050510"

        center = Dot(ORIGIN, radius=0.08, color=WHITE)
        self.add(center)

        circles = []
        dots = []

        for r in [1.2, 2.0, 2.8]:
            circle = Circle(
                radius=r,
                color=BLUE,
                stroke_width=1.5,
                stroke_opacity=0.35
            )
            self.add(circle)

            dot = Dot(
                point=r * RIGHT,
                radius=0.07,
                color=YELLOW
            )
            self.add(dot)
            dots.append(dot)

        t = ValueTracker(0)

        for i, (dot, r) in enumerate(zip(dots, [1.2, 2.0, 2.8])):
            speed = [2.5, 1.7, 1.1][i]
            phase = i * 1.5

            dot.add_updater(
                lambda d, r=r, s=speed, p=phase:
                d.move_to(
                    r * np.array([
                        np.cos(s * t.get_value() + p),
                        np.sin(s * t.get_value() + p),
                        0
                    ])
                )
            )

        self.play(
            t.animate.set_value(2 * PI),
            run_time=8,
            rate_func=linear
        )