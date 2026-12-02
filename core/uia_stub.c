/* uia_stub.c —— MoonBit 与 Rust UIA 桥之间的字符串中转层。
 *
 * 存在的唯一理由：MoonBit 的 String/Bytes 是带引用计数头的 GC 对象，
 * 不能直接当 C 串用；Rust 侧又不能释放 MoonBit 的内存。
 * 于是：
 *   入参 Bytes  -> malloc 复制成 NUL 结尾的 C 串 -> 调 gp_* -> free 副本
 *   出参 char*  -> strlen+memcpy 进 moonbit_make_bytes -> gp_free_string
 *
 * 编译：由 moon 的 native-stub 机制自动带上，include 路径由 moon 注入。
 */

#include "moonbit.h"
#include <windows.h>

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Rust 桥导出的 C ABI，见 native/uia_bridge/src/lib.rs */
extern int32_t gp_init(int32_t apartment);
extern int32_t gp_generation(void);
extern int32_t gp_launch(const char *exe, const char *args_json, const char *workdir);
extern int32_t gp_bind_window(int32_t launcher_pid, int32_t timeout_ms);
extern char *gp_list_windows(void);
extern char *gp_tree(int32_t root, int32_t depth, int32_t hide_offscreen);
extern int32_t gp_find(int32_t parent, const char *locator_json);
extern char *gp_get_prop(int32_t ref, int32_t prop);
extern int32_t gp_screenshot(int32_t ref, const char *out_path);
extern int32_t gp_invoke(int32_t ref);
extern int32_t gp_toggle(int32_t ref);
extern int32_t gp_select_item(int32_t ref);
extern int32_t gp_close(int32_t ref);
extern int32_t gp_set_value(int32_t ref, const char *text);
extern void gp_release(int32_t ref);
extern char *gp_last_error(void);
extern void gp_free_string(char *p);
extern int32_t gp_live_handles(void);

/* ---- 单测可执行物的兜底符号 ----
 * 纯逻辑测试（model/wait/shared）不该依赖 Rust 桥；但 libcore 里带着本 stub，
 * 链接测试 exe 时 gp_* 一律未定义。MSVC 的 /alternatename 只在符号**未被解析**时
 * 才改用别名，所以：
 *   - 正式产物（cli.exe 已链 uia_bridge.dll.lib）→ 用真桥；
 *   - 测试 exe（没链 DLL）→ 落到这些"空实现"，只保证能跑纯逻辑。
 * 这些 stub 不参与任何真实交互，别拿它们当功能实现。 */
int32_t gp_stub_init(int32_t apartment) { (void)apartment; return -2; }
int32_t gp_stub_generation(void) { return 0; }
int32_t gp_stub_launch(const char *a, const char *b, const char *c) {
  (void)a; (void)b; (void)c; return -3;
}
int32_t gp_stub_bind_window(int32_t pid, int32_t timeout_ms) {
  (void)pid; (void)timeout_ms; return -4;
}
char *gp_stub_list_windows(void) { return NULL; }
char *gp_stub_tree(int32_t r, int32_t d, int32_t h) { (void)r; (void)d; (void)h; return NULL; }
int32_t gp_stub_find(int32_t ref, const char *j) { (void)ref; (void)j; return -6; }
char *gp_stub_get_prop(int32_t ref, int32_t prop) { (void)ref; (void)prop; return NULL; }
int32_t gp_stub_screenshot(int32_t ref, const char *p) { (void)ref; (void)p; return -8; }
int32_t gp_stub_invoke(int32_t ref) { (void)ref; return -8; }
int32_t gp_stub_toggle(int32_t ref) { (void)ref; return -8; }
int32_t gp_stub_select_item(int32_t ref) { (void)ref; return -8; }
int32_t gp_stub_close(int32_t ref) { (void)ref; return -8; }
int32_t gp_stub_set_value(int32_t ref, const char *t) { (void)ref; (void)t; return -8; }
void gp_stub_release(int32_t ref) { (void)ref; }
char *gp_stub_last_error(void) { return NULL; }
void gp_stub_free_string(char *p) { (void)p; }
int32_t gp_stub_live_handles(void) { return 0; }

#ifdef _MSC_VER
#pragma comment(linker, "/alternatename:gp_init=gp_stub_init")
#pragma comment(linker, "/alternatename:gp_generation=gp_stub_generation")
#pragma comment(linker, "/alternatename:gp_launch=gp_stub_launch")
#pragma comment(linker, "/alternatename:gp_bind_window=gp_stub_bind_window")
#pragma comment(linker, "/alternatename:gp_list_windows=gp_stub_list_windows")
#pragma comment(linker, "/alternatename:gp_tree=gp_stub_tree")
#pragma comment(linker, "/alternatename:gp_find=gp_stub_find")
#pragma comment(linker, "/alternatename:gp_get_prop=gp_stub_get_prop")
#pragma comment(linker, "/alternatename:gp_screenshot=gp_stub_screenshot")
#pragma comment(linker, "/alternatename:gp_invoke=gp_stub_invoke")
#pragma comment(linker, "/alternatename:gp_toggle=gp_stub_toggle")
#pragma comment(linker, "/alternatename:gp_select_item=gp_stub_select_item")
#pragma comment(linker, "/alternatename:gp_close=gp_stub_close")
#pragma comment(linker, "/alternatename:gp_set_value=gp_stub_set_value")
#pragma comment(linker, "/alternatename:gp_release=gp_stub_release")
#pragma comment(linker, "/alternatename:gp_last_error=gp_stub_last_error")
#pragma comment(linker, "/alternatename:gp_free_string=gp_stub_free_string")
#pragma comment(linker, "/alternatename:gp_live_handles=gp_stub_live_handles")
#endif

/* Bytes -> 临时 C 串（调用方负责 free） */
static char *dup_bytes(moonbit_bytes_t b) {
  if (b == NULL) {
    return NULL;
  }
  int32_t n = Moonbit_array_length(b);
  char *s = (char *)malloc((size_t)n + 1);
  if (s == NULL) {
    return NULL;
  }
  if (n > 0) {
    memcpy(s, b, (size_t)n);
  }
  s[n] = '\0';
  return s;
}

/* char* -> Bytes，并在拷贝后释放 Rust 侧字符串 */
static moonbit_bytes_t take_string(char *p) {
  if (p == NULL) {
    return moonbit_make_bytes(0, 0);
  }
  int32_t n = (int32_t)strlen(p);
  moonbit_bytes_t out = moonbit_make_bytes(n, 0);
  if (n > 0) {
    memcpy(out, p, (size_t)n);
  }
  gp_free_string(p);
  return out;
}

int32_t gpw_launch(moonbit_bytes_t exe, moonbit_bytes_t args_json, moonbit_bytes_t workdir) {
  char *e = dup_bytes(exe);
  char *a = dup_bytes(args_json);
  char *w = dup_bytes(workdir);
  int32_t rc = gp_launch(e, a, w);
  free(e);
  free(a);
  free(w);
  return rc;
}

int32_t gpw_find(int32_t parent, moonbit_bytes_t locator_json) {
  char *q = dup_bytes(locator_json);
  int32_t rc = gp_find(parent, q);
  free(q);
  return rc;
}

int32_t gpw_set_value(int32_t ref, moonbit_bytes_t text) {
  char *t = dup_bytes(text);
  int32_t rc = gp_set_value(ref, t);
  free(t);
  return rc;
}

int32_t gpw_screenshot(int32_t ref, moonbit_bytes_t out_path) {
  char *p = dup_bytes(out_path);
  int32_t rc = gp_screenshot(ref, p);
  free(p);
  return rc;
}

moonbit_bytes_t gpw_list_windows(void) {
  return take_string(gp_list_windows());
}

moonbit_bytes_t gpw_tree(int32_t root, int32_t depth, int32_t hide_offscreen) {
  return take_string(gp_tree(root, depth, hide_offscreen));
}

moonbit_bytes_t gpw_get_prop(int32_t ref, int32_t prop) {
  return take_string(gp_get_prop(ref, prop));
}

moonbit_bytes_t gpw_last_error(void) {
  return take_string(gp_last_error());
}

/* 唯一的睡眠入口。MoonBit 侧只有 wait.mbt 允许调这里，
 * 其他模块一律走 wait_until 的条件轮询，禁止裸 Sleep。 */
void gpw_sleep(int32_t ms) {
  if (ms > 0) {
    Sleep((DWORD)ms);
  }
}

/* 单调毫秒时钟，用于算超时与耗时，不参与绝对时间语义。 */
int64_t gpw_ticks(void) {
  return (int64_t)GetTickCount64();
}

/* 写文本文件（UTF-8，覆盖写）。返回 0 成功、-1 打开失败。
 * 非交互产物（模型 wire、报告）走这里，避免给 MoonBit 侧引入额外 IO 依赖。 */
int32_t gpw_write_file(moonbit_bytes_t path, moonbit_bytes_t content) {
  char *p = dup_bytes(path);
  char *c = dup_bytes(content);
  FILE *f = fopen(p, "wb");
  if (f == NULL) {
    free(p);
    free(c);
    return -1;
  }
  int32_t n = (int32_t)strlen(c);
  if (n > 0) {
    fwrite(c, 1, (size_t)n, f);
  }
  fclose(f);
  free(p);
  free(c);
  return 0;
}

/* 递归建目录（简单实现：逐级 CreateDirectory，已存在不算错）。 */
int32_t gpw_mkdirp(moonbit_bytes_t path) {
  char *p = dup_bytes(path);
  if (p == NULL) {
    return -1;
  }
  for (char *q = p + 1; *q; q++) {
    if (*q == '/' || *q == '\\') {
      char saved = *q;
      *q = '\0';
      CreateDirectoryA(p, NULL);
      *q = saved;
    }
  }
  CreateDirectoryA(p, NULL);
  free(p);
  return 0;
}



/* 读整个文件为字符串（UTF-8 原样）。调用方负责释放。 */
static char *read_whole_file(const char *path) {
  FILE *f = fopen(path, "rb");
  if (f == NULL) {
    return NULL;
  }
  fseek(f, 0, SEEK_END);
  long n = ftell(f);
  fseek(f, 0, SEEK_SET);
  if (n < 0) {
    fclose(f);
    return NULL;
  }
  char *buf = (char *)malloc((size_t)n + 1);
  if (buf == NULL) {
    fclose(f);
    return NULL;
  }
  if (n > 0 && fread(buf, 1, (size_t)n, f) != (size_t)n) {
    free(buf);
    fclose(f);
    return NULL;
  }
  buf[n] = '\0';
  fclose(f);
  return buf;
}

/* 读文件：返回内容（失败返回空 Bytes，由 MoonBit 侧判空）。 */
moonbit_bytes_t gpw_read_file(moonbit_bytes_t path) {
  char *p = dup_bytes(path);
  if (p == NULL) {
    return take_string(NULL);
  }
  char *content = read_whole_file(p);
  free(p);
  return take_string(content);
}
