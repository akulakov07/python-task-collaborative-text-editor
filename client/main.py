import pygame

from client.app import Application


def main():
    pygame.init()

    try:
        Application().run()
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
