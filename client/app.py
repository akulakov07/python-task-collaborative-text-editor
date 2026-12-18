import pygame
import pygame.scrap

from client import config
from client.pages import MenuPage, Page
from client.settings import load_settings, save_settings


class Application:
    def __init__(self):
        pygame.display.set_mode(
            (config.WINDOW_WIDTH, config.WINDOW_HEIGHT), pygame.RESIZABLE
        )
        pygame.display.set_caption(config.WINDOW_TITLE)
        pygame.key.start_text_input()
        pygame.key.set_repeat(
            config.KEY_REPEAT_DELAY, config.KEY_REPEAT_INTERVAL
        )

        try:
            pygame.scrap.init()
        except pygame.error:
            pass

        self._clock = pygame.time.Clock()
        self._font = pygame.font.SysFont(config.FONT_NAME, config.FONT_SIZE)
        self._server_address = load_settings()
        self._menu = MenuPage(self)
        self._page: Page = self._menu
        self._running = True

    @property
    def font(self):
        return self._font

    @property
    def server_address(self):
        return self._server_address

    def save_server_address(self, host, port):
        self._server_address = save_settings(host, port)

    def set_page(self, page):
        self._page = page

    def show_menu(self, status=""):
        self._menu.reset(status)
        self.set_page(self._menu)

    def run(self):
        try:
            while self._running:
                self._page.update()

                for event in pygame.event.get():
                    self._handle_event(event)

                    if not self._running:
                        break

                if self._running:
                    surface = pygame.display.get_surface()
                    surface.fill(config.BACKGROUND_COLOR)
                    self._page.draw(surface)
                    pygame.display.flip()
                    self._clock.tick(config.FPS)
        finally:
            self._page.dispose()

    def _handle_event(self, event):
        if event.type == pygame.QUIT:
            if self._page.close():
                self._running = False
        elif event.type == pygame.VIDEORESIZE:
            width = max(event.w, config.MIN_WINDOW_WIDTH)
            height = max(event.h, config.MIN_WINDOW_HEIGHT)

            if (width, height) != (event.w, event.h):
                pygame.display.set_mode((width, height), pygame.RESIZABLE)
        else:
            self._page.handle_event(event)
