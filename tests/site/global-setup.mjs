import { execFileSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

// 测试前先重建页面：测的必须是"当前快照渲染出来的页面"，
// 而不是某次手动 build 留下的旧 HTML。用 python 跑生成脚本，与 CI/pages 同一条路径。
const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const PY = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");

export default function globalSetup() {
  execFileSync(
    PY,
    [
      path.join(root, "scripts", "build_site.py"),
      "--root", root,
      "--out", path.join(root, "site"),
    ],
    { stdio: "inherit", cwd: root },
  );
}
