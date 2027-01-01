// agent-hooks plugin for the Cline CLI (managed by `agent-hooks install cline`).
// Starts `agent-hooks run session-start` in setup() and hands its text to the
// model once, at the first hook that can carry it. Edit the copy in
// agent-skills, not the installed file. Cline loads the plugin twice per CLI
// session, in separate module instances; only one of them receives hooks, so
// the state below is per instance and the text is delivered once.
import { spawn, type ChildProcess } from "node:child_process"
import { homedir } from "node:os"
import type { AgentPlugin } from "@cline/sdk"

const TOOL = `${homedir()}/.local/bin/agent-hooks`
const ARGS = ["run", "session-start", "--harness", "cline", "--deadline", "10", "--max-chars", "9000"]
// A hook call has a 3 s limit in Cline and the sync takes about 2 s.
const WAIT_MS = 2500

let text = ""
let done = false
let delivered = false
let child: ChildProcess | undefined
let finished: Promise<void> = Promise.resolve()

function start(): void {
  finished = new Promise((resolve) => {
    const end = () => {
      done = true
      resolve()
    }
    try {
      child = spawn(TOOL, ARGS, { stdio: ["ignore", "pipe", "ignore"] })
    } catch {
      end()
      return
    }
    child.stdout?.setEncoding("utf8")
    child.stdout?.on("data", (chunk: string) => {
      text += chunk
    })
    child.on("error", end)
    child.on("close", end)
  })
}

function take(): { appendContext: string } | undefined {
  if (delivered || !done || !text) return undefined
  delivered = true
  return { appendContext: text }
}

const wait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))

process.once("exit", () => child?.kill())

const plugin: AgentPlugin = {
  name: "agent-hooks",
  manifest: { capabilities: ["hooks"] },
  setup() {
    start()
  },
  hooks: {
    async beforeRun() {
      await Promise.race([finished, wait(WAIT_MS)])
      return take()
    },
    beforeTool() {
      return take()
    },
    afterTool() {
      return take()
    },
  },
}
export default plugin
