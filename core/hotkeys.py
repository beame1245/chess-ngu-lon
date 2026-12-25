"""Global keyboard shortcuts plus mouse clicks used by square calibration."""

from __future__ import annotations

from queue import Queue
from typing import Any

from pynput import keyboard, mouse


class GlobalInput:
    def __init__(self, events: Queue[tuple[str, Any]]) -> None:
        self.events = events
        self._tab_down = False
        self._f8_down = False
        self._keyboard_listener: keyboard.Listener | None = None
        self._mouse_listener: mouse.Listener | None = None

    def start(self) -> None:
        self._keyboard_listener = keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release,
        )
        self._mouse_listener = mouse.Listener(on_click=self._on_click)
        self._keyboard_listener.start()
        self._mouse_listener.start()

    def _on_press(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        if key == keyboard.Key.tab and not self._tab_down:
            self._tab_down = True
            self.events.put(("toggle_run", None))
        elif key == keyboard.Key.f8 and not self._f8_down:
            self._f8_down = True
            self.events.put(("toggle_window", None))

    def _on_release(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        if key == keyboard.Key.tab:
            self._tab_down = False
        elif key == keyboard.Key.f8:
            self._f8_down = False

    def _on_click(
        self,
        x: int,
        y: int,
        button: mouse.Button,
        pressed: bool,
    ) -> None:
        if button == mouse.Button.left and pressed:
            self.events.put(("global_click", (int(x), int(y))))

    def stop(self) -> None:
        for listener in (self._keyboard_listener, self._mouse_listener):
            if listener is not None:
                listener.stop()
