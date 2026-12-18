import pygame
from client import config


class TextEditor:
    def __init__(self, session):
        self._session = session
        self._font = pygame.font.SysFont(
            config.FONT_NAME, config.FONT_SIZE
        )
        self._line_height = self._font.get_linesize()
        self._first_row = 0
        self._scroll_x = 0
        self._blink_start = pygame.time.get_ticks()

    def handle_event(self, event):
        if not self._session.is_active:
            return

        if event.type == pygame.TEXTINPUT:
            self._session.insert(event.text)
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_LEFT:
                self._session.move_cursor(self._session.cursor - 1)
            elif event.key == pygame.K_RIGHT:
                self._session.move_cursor(self._session.cursor + 1)
            elif event.key == pygame.K_BACKSPACE:
                self._session.backspace()
            elif event.key == pygame.K_DELETE:
                self._session.delete()
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._session.insert("\n")
            else:
                return
        else:
            return

        self._blink_start = pygame.time.get_ticks()

    def draw(self, surface, rect):
        if rect.width <= 0 or rect.height <= 0:
            return

        text = self._session.text
        lines = text.split("\n")
        before_cursor = text[:self._session.cursor]
        row = before_cursor.count("\n")
        prefix = before_cursor.rsplit("\n", 1)[-1]
        cursor_x = self._font.size(prefix.expandtabs(4))[0]

        visible_rows = max(1, rect.height // self._line_height)
        self._update_scroll(row, cursor_x, len(lines), visible_rows, rect)

        previous_clip = surface.get_clip()
        surface.set_clip(previous_clip.clip(rect))

        try:
            surface.fill(config.EDITOR_BACKGROUND_COLOR, rect)
            last_row = min(self._first_row + visible_rows, len(lines))

            for index in range(self._first_row, last_row):
                line = lines[index].expandtabs(config.TAB_SIZE)
                image = self._font.render(line, True, config.TEXT_COLOR)
                x = rect.x - self._scroll_x
                y = rect.y + (index - self._first_row) * self._line_height
                surface.blit(image, (x, y))

            elapsed = pygame.time.get_ticks() - self._blink_start

            if elapsed // config.CURSOR_BLINK_INTERVAL % 2 == 0:
                x = rect.x + cursor_x - self._scroll_x
                y = rect.y + (row - self._first_row) * self._line_height
                pygame.draw.rect(
                    surface, config.CURSOR_COLOR,
                    (x, y, config.CURSOR_WIDTH, self._line_height)
                )
        finally:
            surface.set_clip(previous_clip)

    def _update_scroll(self, row, cursor_x, line_count, visible_rows, rect):
        max_first_row = max(0, line_count - visible_rows)
        self._first_row = min(self._first_row, max_first_row)

        if row < self._first_row:
            self._first_row = row
        elif row >= self._first_row + visible_rows:
            self._first_row = row - visible_rows + 1

        available_width = max(0, rect.width - 2)

        if cursor_x < self._scroll_x:
            self._scroll_x = cursor_x
        elif cursor_x > self._scroll_x + available_width:
            self._scroll_x = cursor_x - available_width
