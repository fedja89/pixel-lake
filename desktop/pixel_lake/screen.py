import pygame


def show(canvas, frame, target):
    pygame.surfarray.blit_array(canvas, frame.T)
    pygame.transform.scale(canvas.convert(target), target.get_size(), target)
