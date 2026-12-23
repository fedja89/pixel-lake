import { Wormhole } from "./wormhole.js";

const WIDTH = 640, HEIGHT = 360, FLIGHT_FPS = 30;
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
    "December"];
const find = (selector) => document.querySelector(selector);
const view = find("#view"), canvas = find("canvas"), message = find("#message"), panel = find("#panel");
const time = find("#time"), date = find("#date"), smooth = find("#smooth"), pause = find("#pause"), full = find("#full");
const context = canvas.getContext("2d", { alpha: false });
const image = new ImageData(WIDTH, HEIGHT);
const pixels = new Uint32Array(image.data.buffer);
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const calls = new Map();
let paused = calm, can = [], lake, wormhole, opened, flight, touched = -Infinity;

const worker = new Worker("worker.js", { type: "module" });
const send = (what, value) => worker.postMessage([what, value]);

function fit() {
    const dots = devicePixelRatio || 1, whole = document.fullscreenElement === view;
    const high = whole ? innerHeight : Math.max(innerHeight - panel.offsetHeight, innerHeight * 0.7);
    const most = Math.min((whole ? innerWidth : document.documentElement.clientWidth) * dots / WIDTH, high * dots / HEIGHT);
    const scale = (Math.floor(most) / most > 0.8 ? Math.floor(most) : most) / dots;
    canvas.style.width = `${WIDTH * scale}px`;
    canvas.style.height = `${HEIGHT * scale}px`;
}

function show(picture) {
    pixels.set(picture);
    context.putImageData(image, 0, 0);
}

function fly() {
    const seconds = performance.now() / 1000, age = opened === undefined ? 0 : seconds - opened;
    if (lake && (calm || wormhole.opening(age) === 1)) {
        clearInterval(flight);
        flight = wormhole = undefined;
        show(lake);
    } else {
        wormhole.paint(pixels, calm ? 4 : seconds, lake, age);
        context.putImageData(image, 0, 0);
    }
}

function fail(problem) {
    console.error(problem);
    clearInterval(flight);
    view.classList.remove("open");
    panel.disabled = true;
    message.textContent = "The lake could not wake up in this browser. Please try a current version of Firefox, Chrome or Safari.";
}

function clock(minutes) {
    return [Math.floor(minutes / 60), minutes % 60].map((part) => String(part).padStart(2, "0")).join(":");
}

function calendar(day) {
    const when = new Date(Date.UTC(2001, 0, day));
    return `${when.getUTCDate()} ${MONTHS[when.getUTCMonth()]}`;
}

function name(slider, text) {
    slider.setAttribute("aria-valuetext", text);
    slider.nextElementSibling.textContent = text;
}

function follow([hour, day, , ...possible]) {
    if (performance.now() - touched > 700) {
        time.value = Math.floor(hour * 60);
        date.value = Math.floor(day);
        name(time, clock(Math.floor(hour * 60 + 1e-6)));
        name(date, calendar(Number(date.value)));
    }
    can = possible;
    allow();
}

function allow() {
    [...calls.values()].forEach((button, n) => {
        button.disabled = paused || !can[n];
    });
}

function wake() {
    send("awake", !paused && !document.hidden);
    pause.textContent = paused ? "Continue" : "Pause";
    allow();
}

function choose(group, choice, gently) {
    send("choose", { group, choice, smooth: gently && smooth.checked && (group === "season" || group === "time") });
}

function hold(slider, group, value, text) {
    touched = performance.now();
    name(slider, text);
    document.querySelectorAll(`input[name=${group}]`).forEach((button) => {
        button.checked = false;
    });
    choose(group, value, false);
}

function add(parent, tag, properties) {
    const element = Object.assign(document.createElement(tag), properties);
    parent.append(element);
    return element;
}

function build({ choices, calls: visitors }) {
    const groups = find("#groups");
    for (const [group, options] of Object.entries(choices)) {
        const field = add(groups, "fieldset", {});
        add(field, "legend", { textContent: group[0].toUpperCase() + group.slice(1) });
        for (const [n, [choice, label]] of Object.entries(options).entries()) {
            const line = add(field, "label", {});
            const button = add(line, "input", { type: "radio", name: group, value: choice, checked: n === 0 });
            button.addEventListener("change", () => choose(group, choice, true));
            line.append(label);
        }
    }
    const field = add(groups, "fieldset", {});
    add(field, "legend", { textContent: "Call" });
    for (const [what, label] of Object.entries(visitors)) {
        const button = add(field, "button", { type: "button", textContent: label });
        button.addEventListener("click", () => send("call", what));
        calls.set(what, button);
    }
}

worker.onerror = (event) => fail(event.message || "worker");
worker.onmessage = ({ data }) => {
    if (data.pixels) {
        lake = new Uint32Array(data.pixels);
        if (opened === undefined) {
            opened = performance.now() / 1000;
            view.classList.add("open");
            panel.disabled = false;
            wake();
        }
        if (!flight) {
            show(lake);
        }
        follow(data.state);
    } else if (data.progress) {
        message.textContent = data.progress;
    } else {
        fail(data.problem);
    }
};

time.addEventListener("input", () => hold(time, "time", time.value / 60, clock(Number(time.value))));
date.addEventListener("input", () => hold(date, "season", Number(date.value), calendar(Number(date.value))));
pause.addEventListener("click", () => {
    paused = !paused;
    wake();
});
find("#now").addEventListener("click", () => {
    find("input[value=real]").checked = find("input[name=season][value=calendar]").checked = true;
    choose("time", "real", true);
    choose("season", "calendar", true);
});
full.hidden = !document.fullscreenEnabled;
full.addEventListener("click", () => view.requestFullscreen());
canvas.addEventListener("pointermove", ({ offsetX, offsetY }) => {
    send("point", [Math.floor(offsetX * WIDTH / canvas.offsetWidth), Math.floor(offsetY * HEIGHT / canvas.offsetHeight)]);
});
canvas.addEventListener("pointerleave", () => send("point", null));
document.addEventListener("visibilitychange", () => opened !== undefined && wake());
document.addEventListener("fullscreenchange", fit);
addEventListener("resize", fit);

try {
    send("start", Intl.DateTimeFormat().resolvedOptions().timeZone || "");
    const [settings, dust] = await Promise.all([
        fetch("page.json").then((answer) => answer.json()),
        fetch("dust.bin").then((answer) => answer.arrayBuffer()),
    ]);
    build(settings);
    fit();
    wormhole = new Wormhole(settings.wormhole, new Uint8Array(dust), WIDTH, HEIGHT);
    fly();
    flight = setInterval(fly, 1000 / FLIGHT_FPS);
} catch (problem) {
    fail(problem);
}
