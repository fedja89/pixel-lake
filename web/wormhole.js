const TURN = 512, HALF = TURN / 2;
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((step) => step / 16);

const clamp = (value, low, high) => Math.min(Math.max(value, low), high);
const wrap = (value, size) => ((value % size) + size) % size;

function hash01(x, y, seed) {
    let h = Math.imul(x, 374761393) + Math.imul(y, 668265263) + Math.imul(seed, 1442695041) >>> 0;
    h = Math.imul(h ^ h >>> 13, 1274126177) >>> 0;
    return ((h ^ h >>> 16) >>> 0) / 4294967296;
}

function shades(colors, steps) {
    const stops = colors.map((color) => [1, 3, 5].map((at) => parseInt(color.slice(at, at + 2), 16)));
    return Array.from({ length: steps }, (_, step) => {
        const at = step * (stops.length - 1) / (steps - 1);
        const low = Math.min(Math.floor(at), stops.length - 2);
        const [red, green, blue] = stops[low].map((part, n) => Math.floor(part + (stops[low + 1][n] - part) * (at - low)));
        return (0xff000000 | blue << 16 | green << 8 | red) >>> 0;
    });
}

function enlarge(bytes) {
    const large = new Float32Array(TURN * TURN);
    for (let row = 0; row < TURN; row++) {
        for (let column = 0; column < TURN; column++) {
            const top = (row >> 1) * HALF, bottom = ((row + 1 >> 1) % HALF) * HALF;
            const left = column >> 1, right = (column + 1 >> 1) % HALF;
            const sum = bytes[top + left] + bytes[top + right] + bytes[bottom + left] + bytes[bottom + right];
            large[row * TURN + column] = sum / 128 - 4;
        }
    }
    return large;
}

export class Wormhole {
    constructor(settings, dust, width, height) {
        Object.assign(this, { settings, width, height });
        this.dust = enlarge(dust.subarray(0, HALF * HALF));
        this.tint = enlarge(dust.subarray(HALF * HALF));
        this.dustColors = new Uint32Array(settings.dust.flatMap((colors) => shades(colors, settings.shades)));
        this.glow = new Uint32Array(shades(settings.glow, settings.shades));
        this.starColors = settings.star_colors.map((color) => shades(["#000000", color], 8));
        this.stars = Array.from({ length: settings.stars }, (_, star) => [0, 1, 2, 3].map((n) => hash01(star, n, 902)));
        this.furthest = Math.hypot(width, height) / 2;
        const size = width * height;
        this.radius = new Float32Array(size);
        this.along = new Uint16Array(size);
        this.around = new Uint16Array(size);
        this.clear = new Float32Array(size);
        this.dither = new Float32Array(size);
        for (let at = 0; at < size; at++) {
            const column = at % width, row = Math.floor(at / width);
            const x = column - width / 2 + 0.5, y = row - height / 2 + 0.5, radius = Math.hypot(x, y);
            this.radius[at] = radius;
            this.along[at] = wrap(Math.trunc(settings.depth * Math.log(radius)), TURN);
            this.around[at] = wrap(Math.floor(Math.atan2(y, x) / (2 * Math.PI) * TURN), TURN);
            this.clear[at] = clamp((radius - 12) / 130, 0, 1);
            this.dither[at] = BAYER[row % 4 * 4 + column % 4];
        }
    }

    opening(age) {
        const way = clamp(age / this.settings.opens, 0, 1);
        return way * way * (3 - 2 * way);
    }

    paint(result, seconds, scene, age = 0) {
        const { settings, radius, dither, glow } = this;
        const [near, far] = settings.mouth;
        const mouth = far + (near - far) * (1 - Math.exp(-seconds / 5));
        this.paintDust(result, seconds);
        this.paintStars(result, seconds, mouth);
        const reach = mouth + this.opening(age) * (this.furthest + settings.rim - mouth);
        const wide = settings.rim * clamp(reach / 90, 0.22, 1);
        for (let at = 0; at < result.length; at++) {
            if (radius[at] < reach) {
                result[at] = scene && dither[at] < age / 0.8 ? scene[at] : glow[Math.trunc(1.5 + 2 * dither[at])];
            } else {
                const light = 1 - (radius[at] - reach) / wide + 0.35 * (dither[at] - 0.5);
                if (light > 0.3) {
                    result[at] = glow[Math.min(Math.trunc(light * (glow.length - 1)), glow.length - 1)];
                }
            }
        }
    }

    paintDust(result, seconds) {
        const { dust, tint, along, around, clear, dither, dustColors } = this;
        const { dust_speed: speed, shades: steps } = this.settings;
        const gone = seconds * speed, whole = Math.floor(gone), part = gone - whole;
        for (let at = 0; at < result.length; at++) {
            const here = wrap(along[at] - whole, TURN) * TURN + around[at];
            const next = wrap(along[at] - whole - 1, TURN) * TURN + around[at];
            const thick = dust[here] * (1 - part) + dust[next] * part;
            const light = clamp(thick * 0.16 + 0.12, 0, 0.99) * clear[at];
            const shade = Math.trunc(clamp(light * (steps - 1) + dither[at], 0, steps - 1));
            const other = tint[here] * (1 - part) + tint[next] * part > 1.2 * (dither[at] - 0.5);
            result[at] = dustColors[other ? shade + steps : shade];
        }
    }

    paintStars(result, seconds, mouth) {
        const { width, height } = this;
        for (const [angle, spread, start, look] of this.stars) {
            const left = 1 - (start + seconds * this.settings.star_speed) % 1;
            const straight = 26 * (0.15 + 2.2 * spread) / (left + 0.02);
            const away = (straight + Math.hypot(straight, 2 * mouth)) / 2;
            const bright = clamp((1 - left) * 2.2, 0, 1) * (0.35 + 0.65 * look);
            const color = this.starColors[Math.trunc(look * 97) % this.starColors.length][Math.trunc(bright * 7.99)];
            const x = Math.floor(width / 2 + away * Math.cos(2 * Math.PI * angle));
            const y = Math.floor(height / 2 + away * Math.sin(2 * Math.PI * angle));
            const dots = left < 0.22 ? [[0, 0], [1, 0], [0, 1], [1, 1]] : bright > 0.1 ? [[0, 0]] : [];
            for (const [dx, dy] of dots) {
                if (x + dx >= 0 && x + dx < width && y + dy >= 0 && y + dy < height) {
                    result[(y + dy) * width + x + dx] = color;
                }
            }
        }
    }
}
