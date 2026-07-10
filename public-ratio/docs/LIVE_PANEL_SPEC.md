# 公設比即時面板 — Live Mode 三灰燈接線 Spec(v0.1)

> **[快照橫幅 · 2026-08-15 加註]**
>
> **本檔是 2026-06-06 前後的設計快照(v0.1,入庫前產物),不是現況規格。**
> 內文所有現在式敘述反映的是那個時點。已知漂移(逐項可驗,非概括):
>
> - 下方「狀態」行寫「待…入庫」,但本檔與該面板早已在 repo 內。
> - golden 34.0656% 是**已被取代的舊值**,出現於三處:頁首「合規」行、
>   §2 的「T3-3 Golden 命中(RATIO_GOLDEN)」條、以及 §8「驗收條件」。
>   registry 現值為 34.0590%(2026-06-07 依 ADR-003 §3 重錨定)。
>   **而 §9「與 kuma-bim-platform 的對齊」的「golden 對齊」條,本檔自己就
>   完整記載了這次重錨定** —— 也就是說,它在同一份文件裡與自己矛盾。
> - §3 列為 contract 檔的 `metadata_schema.json` 已不存在:全庫無任何程式碼
>   載入它,已於 GRAVE commit (internal governance record, not published) 移除(該 commit message 載明依據與
>   取回用的 blob sha256)。
>
> **現況權威在 repo 內的測試與 ADR,不在本檔。**
>
> 逐行修理已裁定不做:在一份整體陳舊的文件裡把其中一行修新,會讓讀者以為其餘
> 部分也是新的 —— 局部修復本身就是一種對全域新鮮度的宣稱。理由記於 (internal governance record, not published)。
>
> 本橫幅自帶日期,所以它自己也是一則有日期的敘述,不是無期限的現況宣告。
> 上列一律以**內容**指涉(章節名、條目名、行文特徵),不用行號:本橫幅自己就
> 把下方每一行往後推,任何行號在它落地的瞬間即失效;內容錨對日後任何插入
> 同樣免疫,行號換算只能免疫這一次。

狀態:web thread 產出之參考實作 + 規格,待 CC thread 與 kuma-bim-platform 對齊後入庫。
日期:2026-06-06 接續 handoff《公設比語意收斂 · 代書 decode · S3 隱私修復》§二-8。
合規:本包零戶級資料;某343戶都更住宅案 registry 僅含已入 origin 的聚合事實(29,020/70,980/100,000、golden 34.0656%);示範資料為合成數字。

## 0. 目的與範圍

交付一個能在 Archicad 旁即時顯示公設比與三檢核燈號的浮動面板,並把三件事規格化:T3 三檢核定義、GUI metadata 三層 schema、registered-share 閉合驗證的責任歸屬。逐戶五池分攤、棟別下鑽不在本 spec 範圍(卡代書 Q1~Q3,依 handoff §二-1/2)。

## 1. 架構決策(ADR 候選)

「在 Archicad 中開面板」的三條路徑評估如下。Archicad 官方 Python Palette 為實驗性功能,僅能管理與執行腳本並在 console 回報結果,無法承載自訂常駐 UI;Tapir 為社群維護的 Add-On,在官方 JSON API 上註冊額外指令,其腳本啟動面板仍在開發中;真正原生 palette 需走 C++ DevKit,跨版本維護成本高。

裁定:**Phase 1 採置頂浮動面板**(獨立 Python/tkinter 視窗,走 port 19723 JSON API 輪詢 Zone),體感等同 palette,與 kuma-bim-platform 既有浮動視窗概念同形;Phase 2 若需原生化再評估 C++ Add-On 或 Tapir palette 成熟度。此決策若 Kuma 認可,建議由 CC thread 落為 ADR-003。

連線紀律:JSON API 同時僅允許一條連線。開面板前須關閉 Claude Desktop 的 kuma-archicad MCP server(或反之);連不上即為灰燈,不是錯誤。

## 2. T3 三檢核定義(任務 1)

三態語意:`PASS / FAIL / NOT_CONNECTED`,僅此三態。`NOT_CONNECTED`(灰)專屬於「該檢核的輸入缺席」;live 資料一旦接上,必須收斂為 PASS 或 FAIL,不允許殘灰或第四態。實作:`t3_checks.py`(純函式、無 I/O、無 default)。

**T3-1 登記持分閉合(REGISTRY_CLOSURE)**:住戶持分 + 車位持分 == 分母,整數精確相等(29,020 + 70,980 == 100,000)。輸入 = case registry。registry 未載入 → 灰;載入但不閉合 → 紅。本檢核獨立重驗,不信任 loader 的結果(雙向自檢);測試已涵蓋「記憶體中被改壞、繞過 loader」的情境。

**T3-2 面積鏈閉合(AREA_CHAIN)**:live Zone 聚合值對「登記面積事實」逐項對帳——專有總面積一項、各池原始面積各一項,容差 `tolerances.area_m2`(預設 0.5 ㎡,來源:decode 全棟重算最大誤差 0.087 ㎡的保守上界,屬 T1 輸入可調)。登記面積事實未填(TBV)→ 灰;模型未連線 → 灰;存在未分類 Zone → **紅**(面積鏈在有未認領面積時不可信,直接列出未分類值清單,不得靜默丟棄);live 池無對應登記事實、或登記池無 live Zone → 紅。

**T3-3 Golden 命中(RATIO_GOLDEN)**:依公式 PR-1 由 live 資料計得之公設比,對 golden 34.0656% 在 `tolerances.ratio_pp`(預設 0.005 個百分點,暫定待裁示)內命中。golden 缺 → 灰;計算值不可得 → 灰。輸入契約:**僅當未分類 Zone = 0 時,計算值才可進入本檢核**;否則面板須傳 None(灰),避免帶著缺口的數字僥倖過 golden。

三顆灰燈即 Live Mode 驗收清單:某343戶都更住宅案 registry 在今日出廠狀態為 T3-1 綠、T3-2/T3-3 灰;填完 TBV、接上模型後三綠 = 驗收通過。

### 2.1 語意修訂（2026-06-06 雙軌化，依代書表對帳發現）

代書算法與執照圖算法為兩套量測口徑，BIM 值永不會精確命中登記值。故 T3-3 改為**登記內部一致性**：由 registered_areas + 持分依 PR-1 自算公設比對 golden；BIM 計算值改為雙軌並列顯示（BIM 公設比、登記公設比、差 pp），BIM 與登記的逐項差距由 T3-2 差表量化（含主建/陽台拆分與 raw/effective 池值）。已知發現：代書表 V 欄 = 34.0590%，與 golden 34.0656% 差 0.0066pp，待 golden 溯源（疑為未補屋突版）；面板專有範圍較清單多 1,819.3 ㎡，待樓層層級掐查。登記事實來源：115.06.02 代書總登面積計算表（補屋突版）。

## 3. GUI metadata 三層 schema(任務 2)

契約檔:`metadata_schema.json`(JSON Schema draft-07)。三層定義:T1 公式輸入——登記事實與容差,每個值必帶 `provenance{source, doc, date, tbv?}`,值可為 null(= TBV,驅動灰燈),但 provenance 不可缺;T2 展示事實——案名、模式、Zone 數、連線狀態等非計算性脈絡;T3 計算檢核——固定三筆,鍵名與狀態列舉鎖死在 schema。`computed` 區塊僅放派生值(formula_id = PR-1、公設比、專有/共有小計、各池有效面積與係數),派生值回寫 T1 即違憲(引用鏈可追溯原則)。

公式 PR-1 顯式定義於 `compute.py` docstring:`公設比 = 共有分攤總和 ÷ (專有總和 + 共有分攤總和)`,其中社區大公類池之係數 = 登記原始持分 29,020/100,000,其餘池係數 1.0,係數歸屬由 registry 的 `pool_share_basis` 宣告,程式內零魔術數字。若 repo 既有公式與 PR-1 不同,golden 檢核會直接暴露,以 repo 為準回填本 spec。

## 4. 閉合驗證責任歸屬(任務 3)

單一硬閘門 = `registry_loader.load()`:登記持分必須存在、為整數、精確閉合,provenance 必須完整,任何違反即 `RegistryError`,面板拒絕啟動;**永不注入 default**,選填事實缺席就保持 None 並在下游顯示為灰,絕不在 loader 補值。T3-1 在顯示層獨立重驗同一閉合(雙向自檢),loader 通過不構成 UI 的證明。live Zone 資料**不經 loader**,由 `ac_live` 進場、交 T3-2/T3-3 裁決。責任分界一句話:loader 管登記事實的入場資格,T3 管登記事實與 live 事實的對帳。

## 5. Live binding 與 discovery

分類載體有兩種：Property 或分類系統。`classify_property` 填「群組/名稱」走 Property；填 `classification:<系統名>` 則改走分類系統（GetClassificationsOfElements），Zone 的分類值取項目 id（缺則 name），未指定項目的 Zone 歸未分類。系統名不中時錯誤訊息會列出全部可用系統名供比對（某343戶都更住宅案案例：「區分所有」為分類系統而非 Property）。第三種載體為區域圖章 GDL 參數：填 `gdl:<參數內部名>`，經 Tapir Add-On 的 GetGDLParametersOfElements 讀取（雙 namespace fallback：TapirCommand / AdditionalJSONCommands）；內部名用 list_gdl_params.py 倒出樣本 Zone 參數、依值反查（對話框顯示的中文是描述，API 只認 ASCII 內部名）。GDL 批次縮為 20/批。

property 一律**依名稱**在執行期解析(`Group/Name` 或裸名),禁止沿用任何索引快取——索引是專案特定的,自來水園區的 PROP_IDX 不適用某343戶都更住宅案。流程:開著某343戶都更住宅案模型執行 `python -X utf8 public_ratio_panel.py --discover` 列出全部 property 名稱 → 把面積與共專分類兩個 property 名填入 registry 的 `live_binding` → 在 `pool_map` 把分類值映射到 `EXCLUSIVE_MAIN / EXCLUSIVE_BALCONY / EXCLUDED / 池鍵`。未映射的分類值會以紅燈 + 清單暴露,等同 gap analysis。讀取走每批 50 Zone、每 Zone 僅 2 個 property,千餘 Zone 約數十秒,毋需兩段式。

### 5.1 樓層過濾:名稱黑名單 → FS 錨點白名單(ADR-004,2026-06-07 換軌)

樓層過濾由原 `live_binding.story_exclude` 名稱黑名單換軌為**白名單門檻 + 名稱錨點**。registry 案例檔新增頂層節點(與 `t3_2_tolerances` 同層,provenance 必填):

```json
"story_filter": {
  "mode": "min_story_anchor",
  "anchor_name": "FS",
  "provenance": { "source": "office_convention", "doc": "...", "date": "2026-06-07" }
}
```

語意:錨點存**名稱不存序號**(插刪樓層會重排序號;名稱由 `GetStories` 執行時解析,NFKC + trim 精確比對,語意等同清單追蹤樓層物件)→ 得 anchor floorIndex;zone 的 `tapir:floorIndex` ≥ anchor index 才納入(含 FS 本層)。**錨點找不到 = 大聲失敗**:面板亮配置紅燈、訊息 `anchor story not found: <name>`、**絕不靜默全收**、不拋未處理例外。與黑名單**並存取交集**(先 ≥ 錨點、再剔黑名單,黑名單成為「錨點以上垃圾層」逃生門);僅黑名單 → 現行為;節點缺席 → fallback 黑名單(舊案逐位元不變,同 `t3_2_tolerances` 的 fallback 紀律)。可觀察性:過濾報告行(`filtered below anchor FS: N zones / X m2` + 黑名單剔除另列)永遠攤在明處。`anchor_name` 解析需 `tapir:floorIndex` 樓層資料。錨點解析函式接受 stories list 注入,測試不依賴 Archicad。

制度前提:事務所建模慣例「FS 以下皆非建築層」(空層、基本元素、面積計算圖、模板層、圖樣本等),此機制因該前提而可信。換軌驗收用 `scripts/compare_story_filters.py`:實機讀一次 Zone,印黑名單版 vs 錨點版聚合 diff,逐位元一致才移除黑名單;有差異則 diff 回報 Kuma 逐筆裁定,不自行調整數字。

## 6. 編碼與部署紀律

所有 .py 與 .json 檔位元組層級純 ASCII(中文 UI 字串集中於 labels.json 以 \uXXXX escape 存放),因此任何下載/轉碼路徑都不會損壞內容,cp950 風險歸零;面板為 GUI 程式,不向 console 印非 ASCII。部署:整包放到本機(建議 `<local>/ac-live-panel/`),`pip install archicad`,先跑 `python -X utf8 -m unittest discover -s tests -v`(預期 15 passed),再 `python -X utf8 public_ratio_panel.py --mock` 看三綠示範,最後以 `--registry case_registry\case_343.json` 進入真實案。下載後可用 `python -c "import ast; ast.parse(open(r'...\public_ratio_panel.py', encoding='utf-8').read()); print('SYNTAX OK')"` 複驗。

## 7. TBV 清單(填完即可驗收)

| # | 項目 | 填入位置 | 來源 |
|---|------|----------|------|
| 1 | 五池識別(以真實池名取代 POOL_1_TBV~POOL_5_TBV)與各池 share_basis | case_343.json `registered_areas.pools` / `pool_share_basis` | decode 報告 repo 版 §五 |
| 2 | 專有總面積與各池登記面積 | 同上 `registered_areas` | 同上(戶級驗證值僅在 <local> 全文版,勿入庫) |
| 3 | 面積 property 名 / 共專分類 property 名 | `live_binding.area_property` / `classify_property` | `--discover` 輸出 |
| 4 | 分類值 → 池/專有 的 pool_map | `live_binding.pool_map` | 某343戶都更住宅案模型分類慣例 |
| 5 | ratio_pp 容差是否維持 0.005 | `tolerances.ratio_pp` | Kuma 裁示 |
| 6 | Phase 1 架構裁定 → ADR-003 | kuma-bim-platform docs | 本 spec §1 |

## 8. 驗收條件

mock 模式三綠且顯示 34.0656%(已由測試鎖定);某343戶都更住宅案模式在 TBV 全填、模型開啟後:T3-1 綠、T3-2 全項在 0.5 ㎡內對帳通過、T3-3 以 live 資料命中 golden 34.0656%——三綠即 Live Mode 驗收完成。任何一灰代表輸入缺席(回查 TBV 清單),任何一紅代表真實缺陷(未分類 Zone、對帳超差、golden 落空),不得以調容差掩蓋紅燈,容差調整須在 registry 留 provenance。

## 9. 與 kuma-bim-platform 的對齊(reconciliation)


### 9.1 入庫對齊結果(CC thread 2026-06-07,ADR-003 定案)

- **T3 三態**:與 repo 既有 grey-state(commit (internal governance record, not published))語意一致,無出入,照原樣入庫。
- **registered-share loader**:repo 既有 `public-ratio/src/public_ratio.py`(`compute_public_ratio`,Decimal)為純量正本;本包 `compute.py` 為 Zone/池聚合層,兩者同公式 PR-1,在補屋突版輸入下同收斂於 34.0590%(純量 0.3405902793688326 / 面板浮點 0.3405902793688322,13+ 位有效數一致)。兩者並存、不分叉。
- **模組落位與更名**:本包 `registry_loader.py` 與 repo 既有同名 YAML loader 衝突,入庫更名為 `case_registry_loader.py`;`ac_live.py` 落 `public-ratio/src/`(診斷腳本與測試共用,避免 app→module 反向相依)。`compute.py` / `t3_checks.py` 維持原名。
- **golden 對齊**:golden 溯源已結(ADR-003 §3)。舊 golden 34.0656% = 未補屋突版(社區大公毛 7766.90);補屋突版真值 34.0590%(7760.53),差額 0.0066pp 全部 = 社區大公 daishu 係數 +6.37 ㎡。golden 重錨定為 34.0590%,T3-3 由誠實紅燈轉為 PASS(登記內部一致)。本節 §2.1「待 golden 溯源」一句即此結案。

### 9.2 T3-2 容差策略(Kuma 裁示 2026-06-07:純逐項 ×1.5,無下限)

- 政策 `per_item_abs`,multiplier 1.5,容差 = 2026-06-07 結帳逐項差絕對值 ×1.5(主建 191.96 / 陽台 41.01 / A大 28.62 / A小 7.47 / B大 1.68 / B小 8.99 / 社區大公 9.56)。registry 案例檔新增 `t3_2_tolerances` 節點(值帶 provenance + `figure_map` 綁定友善名→檢核 figure id)。
- 語意:T3-2 改為**回歸警報**而非驗收門檻。綠 = 已知口徑差未漂移;任一項超容差 = 紅並指名超出池別;差表照常並列,綠燈時顯示「差 / 容差」。缺 `t3_2_tolerances` → fallback 單一 `tolerances.area_m2`(舊案不受影響)。
- 已知風險:B大 ±1.68 ㎡ 邊際最小,改模易誤報;若日後成真,補 `max(tol, pool*0.5%)` 下限為 schema 一行 + check 一行,另開小 ADR 註記。
