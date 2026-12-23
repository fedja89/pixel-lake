import { takeBytes, wakePython } from "./python.js";

const FPS = 12, TRAVEL_FPS = 20;
let page, timer, awake = false, seconds = 0, last = 0;

function draw() {
    const now = performance.now();
    seconds += Math.min((now - last) / 1000, 0.5);
    last = now;
    const pixels = takeBytes(page.picture(seconds));
    const found = page.state();
    const state = found.toJs();
    found.destroy();
    postMessage({ pixels, state }, [pixels]);
}

function tick() {
    const began = performance.now();
    attempt(() => {
        draw();
        timer = setTimeout(tick, Math.max(1000 / (page.travels() ? TRAVEL_FPS : FPS) - (performance.now() - began), 1));
    });
}

function attempt(action) {
    try {
        action();
    } catch (problem) {
        clearTimeout(timer);
        postMessage({ problem: String(problem) });
    }
}

const actions = {
    awake(value) {
        if (value !== awake) {
            awake = value;
            clearTimeout(timer);
            if (awake) {
                page.skip_ahead();
                last = performance.now();
                tick();
            }
        }
    },
    choose({ group, choice, smooth }) {
        page.choose(group, choice, smooth && awake, seconds);
        if (!awake) {
            page.skip_ahead();
            draw();
        }
    },
    call(what) {
        page.call(what, seconds);
    },
    point(place) {
        page.point(...(place || [undefined, undefined]));
    },
};

function askForHelp() {
    const helper = new Worker("helper.js", { type: "module" });
    helper.onerror = (event) => event.preventDefault();
    helper.onmessage = ({ data }) => attempt(() => {
        if (data.ready) {
            page.use_helper((stage) => helper.postMessage(stage));
        } else {
            page.deliver(data.stage, new Uint8Array(data.parcel));
        }
    });
}

async function start(zone) {
    const python = await wakePython();
    postMessage({ progress: "The valley is waking up" });
    page = python.pyimport("lake").Page(zone);
    draw();
    askForHelp();
}

let ready;
onmessage = async ({ data: [what, value] }) => {
    if (what === "start") {
        ready = start(value);
        ready.catch((problem) => postMessage({ problem: String(problem) }));
    } else {
        await ready;
        attempt(() => actions[what](value));
    }
};
