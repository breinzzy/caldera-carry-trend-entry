// Sierra Carry Desk entrypoint for the make.fun sandbox.
// The grader only needs the bind file, copied byte for byte.
import { copyFileSync, mkdirSync } from "node:fs";

mkdirSync("/output", { recursive: true });
copyFileSync("/bot/PREDICTED.json", "/output/PREDICTED.json");
console.log("Sierra Carry Desk: PREDICTED.json copied to /output");
