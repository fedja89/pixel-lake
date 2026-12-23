import { takeBytes, wakePython } from "./python.js";

const python = await wakePython();
const helper = python.pyimport("lake").Helper();
onmessage = ({ data: stage }) => {
    const parcel = takeBytes(helper.arrange(stage));
    postMessage({ stage, parcel }, [parcel]);
};
postMessage({ ready: true });
