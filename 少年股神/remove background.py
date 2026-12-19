from PIL import Image, ImageSequence

gif = Image.open("cat_dancing.gif")

frames = []
durations = []

for frame in ImageSequence.Iterator(gif):
    durations.append(frame.info.get("duration", 100))
    frame = frame.convert("RGBA")
    pixels = frame.load()

    for y in range(frame.height):
        for x in range(frame.width):
            r, g, b, a = pixels[x, y]

            if g > 100 and g > r * 1.5 and g > b * 1.5:
                pixels[x, y] = (0, 0, 0, 0)

    frames.append(frame)

frames[0].save(
    "cat_transparent.gif",
    save_all=True,
    append_images=frames[1:],
    duration=durations,
    loop=gif.info.get("loop", 0),
    disposal=2
)