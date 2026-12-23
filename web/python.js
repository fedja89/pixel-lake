import { loadPyodide } from "./pyodide/pyodide.mjs";

export async function wakePython() {
    const [python, lake] = await Promise.all([
        loadPyodide({ indexURL: new URL("pyodide/", import.meta.url).href }),
        fetch("lake.zip").then((answer) => answer.ok ? answer.arrayBuffer() : Promise.reject(new Error("lake.zip is missing"))),
    ]);
    await python.loadPackage("numpy", { messageCallback() {} });
    python.unpackArchive(lake, "zip", { extractDir: "/lake" });
    python.runPython(`
import shutil, sys
shutil.copytree("/lake/usr", "/usr", dirs_exist_ok=True)
sys.path.insert(0, "/lake")
`);
    return python;
}

export function takeBytes(thing) {
    const view = thing.getBuffer("u8");
    const bytes = view.data.slice().buffer;
    view.release();
    thing.destroy();
    return bytes;
}
