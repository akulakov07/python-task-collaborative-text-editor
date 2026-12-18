import pygame
import pygame.scrap

from client import config


class TextField:
    def __init__(self, text=""):
        if text and not text.isprintable():
            raise ValueError("Non-printable characters are not allowed")

        self._text = text
        self._cursor = len(text)

    @property
    def text(self):
        return self._text

    def handle_event(self, event):
        if event.type == pygame.TEXTINPUT:
            self._insert(event.text)
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_LEFT:
                self._cursor = max(0, self._cursor - 1)
            elif event.key == pygame.K_RIGHT:
                self._cursor = min(len(self._text), self._cursor + 1)
            elif event.key == pygame.K_BACKSPACE and self._cursor > 0:
                self._text = (
                    self._text[:self._cursor - 1]
                    + self._text[self._cursor:]
                )
                self._cursor -= 1
            elif event.key == pygame.K_DELETE:
                self._text = (
                    self._text[:self._cursor]
                    + self._text[self._cursor + 1:]
                )
            elif event.key == pygame.K_v and event.mod & pygame.KMOD_CTRL:
                self._paste()

    def _paste(self):
        data = pygame.scrap.get(pygame.SCRAP_TEXT)

        if data:
            text = data.rstrip(b"\0").decode("utf-8")
            self._insert(text)

    def _insert(self, text):
        if not text.isprintable():
            return

        self._text = (
            self._text[:self._cursor]
            + text
            + self._text[self._cursor:]
        )
        self._cursor += len(text)

    def draw(self, surface, font, rect, focused):
        color = config.CURSOR_COLOR if focused else config.BORDER_COLOR

        pygame.draw.rect(surface, config.FIELD_BACKGROUND_COLOR, rect)
        pygame.draw.rect(surface, color, rect, 1)

        inner = rect.inflate(-2 * config.INNER_PADDING, -4)
        cursor_x = font.size(self._text[:self._cursor])[0]
        offset = max(0, cursor_x - inner.width + config.CURSOR_WIDTH)

        previous_clip = surface.get_clip()
        surface.set_clip(previous_clip.clip(inner))

        try:
            image = font.render(self._text, True, config.TEXT_COLOR)
            x = inner.x - offset
            y = rect.centery - image.get_height() // 2

            surface.blit(image, (x, y))

            if focused:
                pygame.draw.rect(
                    surface,
                    config.CURSOR_COLOR,
                    (x + cursor_x, y, config.CURSOR_WIDTH,
                     font.get_height())
                )
        finally:
            surface.set_clip(previous_clip)
