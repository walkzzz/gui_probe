// 标注基线覆盖率（P5 的 DoD 口径）。
//
// 分母来自 `tests/samples/notepad_screens.md`：那里被人工标注过的节点，才算覆盖率的一部分。
// 这份 md 是给人看的，定位列是中文散文（"`name` 含 `未修改`"、"`ContentTextBlock` * 6"），
// 所以这里只解析能解析的部分，解析不了的条目明确丢掉并在输出里报出来，不假装覆盖。

/// 名字的比较方式。md 里 "含"、"以…开头"、正则三种写法都要能对上，否则覆盖率会虚高。
#derive(Eq)
pub enum NameMatch {
  Exact
  Contains
  Prefix
  RegexLit
}

/// 一条可判定的基线条目：定位条件（空串表示该维度不约束）。
pub struct BasePred {
  ct : String
  cls : String
  auto : String
  name : String
  name_kind : NameMatch
  // 断言里写了 "enabled"/"可点" 的条目，命中节点必须 enabled 才算过
  want_enabled : Bool
}

/// 整份基线：解析出来的条目 + 丢弃的条目及原因。
pub struct Baseline {
  items : Array[BasePred]
  pages : Int
  skipped : Array[String]
}

/// 覆盖率结果：分母、命中、漏掉的条目。
pub struct CoverStats {
  total : Int
  hit : Int
  misses : Array[String]
}

fn kind_text(k : NameMatch) -> String {
  match k {
    NameMatch::Exact => "exact"
    NameMatch::Contains => "contains"
    NameMatch::Prefix => "prefix"
    NameMatch::RegexLit => "regex"
  }
}

pub fn CoverStats::coverage(self : CoverStats) -> Double {
  if self.total == 0 {
    0.0
  } else {
    (self.hit.to_double() * 100.0) / self.total.to_double()
  }
}

/// 一位小数的百分比文本：`90.9%`。整数运算，避免浮点打印出一长串。
pub fn CoverStats::coverage_text(self : CoverStats) -> String {
  if self.total == 0 {
    return "0.0%"
  }
  let tenths = (self.hit * 1000 + self.total / 2) / self.total
  let whole = tenths / 10
  let frac = tenths % 10
  whole.to_string() + "." + frac.to_string() + "%"
}

pub fn CoverStats::wire(self : CoverStats) -> String {
  "cover items=" +
  self.total.to_string() +
  " hit=" +
  self.hit.to_string() +
  " missed=" +
  self.misses.length().to_string() +
  " coverage=" +
  self.coverage_text()
}

/// 把一行表格拆成单元格；`|` 在定位串里不会出现。
fn split_row(line : String) -> Array[String] {
  let cells : Array[String] = []
  for c in line.split("|") {
    cells.push(c.trim().to_owned())
  }
  cells
}

/// 抽反引号里的片段。md 的定位列全靠反引号圈住字段名和值。
fn backtick_segs(s : String) -> Array[String] {
  let out : Array[String] = []
  let cur = StringBuilder()
  let mut inside = false
  for ch in s {
    if ch == '`' {
      if inside {
        out.push(cur.to_string())
        cur.reset()
      }
      inside = !inside
      continue
    }
    if inside {
      cur.write_char(ch)
    }
  }
  out
}

/// 解析一条定位串。返回 `None` 表示这条定位不可判定（例如"进程族 | —"）。
fn parse_locator(cell : String, want_enabled : Bool) -> BasePred? {
  let segs = backtick_segs(cell)
  let mut ct = ""
  let mut cls = ""
  let mut auto = ""
  let mut nm = ""
  let mut kind = NameMatch::Exact
  // 正则：md 里写成 "，正则 `^\d+ 个字符$`"，直接取那个片段当名字模式
  let mut has_regex = false
  for seg in segs {
    if seg.has_prefix("^") || seg.has_suffix("$") {
      nm = seg.trim().to_owned()
      kind = NameMatch::RegexLit
      has_regex = true
    }
  }
  let mut i = 0
  while i < segs.length() {
    let seg = segs[i]
    if has_regex && (seg.has_prefix("^") || seg.has_suffix("$")) {
      i = i + 1
      continue
    }
    if seg == "name" {
      let next = if i + 1 < segs.length() {
        segs[i + 1].trim().to_owned()
      } else {
        ""
      }
      nm = next
      // "以 `X` 开头" → Prefix；"`name` 含 `X`" → Contains
      kind = if cell.contains("开头") {
        NameMatch::Prefix
      } else {
        NameMatch::Contains
      }
      i = i + 2
      continue
    }
    match seg.split_once("=") {
      Some((k, v)) => {
        let key = k.trim().to_owned()
        let val = v.trim().to_owned()
        if key == "class_name" {
          cls = val
        } else if key == "control_type" {
          ct = val
        } else if key == "automation_id" {
          // "`automation_id=Tabs` → `automation_id=TabListView`"：取最后一个，命中列表本身
          auto = val
        } else if key == "name" {
          nm = val
          kind = NameMatch::Exact
        }
      }
      None => {
        // 裸名字（`ContentTextBlock` * 6）在标注里指的是 automation_id，
        // 不是 control_type：状态栏那 6 个节点实际是 TextBlock。
        if auto.is_empty() && !seg.trim().is_empty() {
          auto = seg.trim().to_owned()
        }
      }
    }
    i = i + 1
  }
  if ct.is_empty() && cls.is_empty() && auto.is_empty() && nm.is_empty() {
    return None
  }
  Some({
    ct: ct,
    cls: cls,
    auto: auto,
    name: nm,
    name_kind: kind,
    want_enabled: want_enabled,
  })
}

/// 去重键：同一节点在多个页面出现只算一次；比较字段而不是整串。
fn pred_key(p : BasePred) -> String {
  p.ct +
  "|" +
  p.cls +
  "|" +
  p.auto +
  "|" +
  kind_text(p.name_kind) +
  "|" +
  p.name +
  (if p.want_enabled { "|enabled" } else { "" })
}

/// 解析 md。只认 `## S0xx` 段落里的三列表格；`external` 段落没有表格，天然被排除。
pub fn parse_baseline(text : String) -> Baseline {
  let items : Array[BasePred] = []
  let skipped : Array[String] = []
  let mut page = ""
  let mut pages = 0
  let seen : Array[String] = []
  for raw_line in text.split("\n") {
    let line = raw_line.to_owned()
    if line.contains("## S0") {
      pages = pages + 1
      let t = line.trim()
      page = if t.length() >= 8 {
        t[3:8].to_owned()
      } else {
        ""
      }
      continue
    }
    if line.contains("## external") {
      page = ""
      continue
    }
    if !line.has_prefix("|") {
      continue
    }
    if line.contains("---") || line.contains("定位") {
      continue
    }
    let cells = split_row(line)
    if cells.length() < 3 {
      continue
    }
    let node = cells[1]
    let locator = cells[2]
    let assertion = cells[3]
    let want_enabled = assertion.contains("enabled") || assertion.contains("可点")
    match parse_locator(locator, want_enabled) {
      Some(p) => {
        let key = pred_key(p)
        if seen.contains(key) {
          continue
        }
        seen.push(key)
        items.push(p)
      }
      None => skipped.push(page + "/" + node + ": " + locator)
    }
  }
  { items: items, pages: pages, skipped: skipped }
}

/// 正则只支持 "^\d+ <后缀>$" 这一种形态；中间必须全是数字。
fn regex_hit(raw : String, name : String) -> Bool {
  let mut body = raw
  if body.has_prefix("^") {
    body = body[1:].to_owned()
  }
  if body.has_suffix("$") && body.length() > 0 {
    body = body[:body.length() - 1].to_owned()
  }
  match body.split_once("\\d+") {
    Some((prefix, suffix)) => {
      // 不能 trim：空格在 "\d+ 个字符" 里是有意义的，trim 会把中间的数字也吃掉
      let pre = prefix.to_owned()
      let suf = suffix.to_owned()
      if !name.has_prefix(pre) || !name.has_suffix(suf) {
        return false
      }
      let middle = name[pre.length():name.length() - suf.length()].to_owned()
      // 名里的数字只有"行/列"和"时间"形态会被 normalize_name 折叠，
      // "0 个字符"原样保留，所以这里要求中间全是数字。
      let mut digits = middle.length() > 0
      for ch in middle {
        if ch < '0' || ch > '9' {
          digits = false
        }
      }
      digits
    }
    None => name.contains(body.trim())
  }
}

/// 名字比对。快照里的名字可能已被 normalize_name 处理过。
fn name_match(p : BasePred, name : String) -> Bool {
  if p.name.is_empty() {
    return true
  }
  match p.name_kind {
    NameMatch::Exact => name == p.name
    NameMatch::Contains => name.contains(p.name)
    NameMatch::Prefix => name.has_prefix(p.name)
    NameMatch::RegexLit => regex_hit(p.name, name)
  }
}

fn node_hit(p : BasePred, n : NodeView) -> Bool {
  let name = normalize_name(n.name)
  (p.ct.is_empty() || n.control_type == p.ct) &&
  (p.cls.is_empty() || n.class_name == p.cls) &&
  (p.auto.is_empty() || n.automation_id == p.auto) &&
  (!p.want_enabled || n.enabled) &&
  name_match(p, name)
}

/// 分子 = 至少有一个节点同时满足所有定位条件的条目数。
pub fn evaluate(b : Baseline, snap : Snapshot) -> CoverStats {
  let nodes = snap.root.flatten()
  let mut hit = 0
  let misses : Array[String] = []
  for p in b.items {
    let mut found = false
    for n in nodes {
      if node_hit(p, n) {
        found = true
        break
      }
    }
    if found {
      hit = hit + 1
    } else {
      misses.push(
        "miss " +
        p.ct +
        " " +
        p.cls +
        " " +
        p.auto +
        " " +
        kind_text(p.name_kind) +
        ":" +
        p.name,
      )
    }
  }
  { total: b.items.length(), hit: hit, misses: misses }
}
