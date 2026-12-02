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

#include <stdint.h>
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
