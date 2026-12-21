/* tsm_core.js — browser-side port of the tsm parsers + GZEI compute.
 *
 * Ported 1:1 from tsm/mnd.py, tsm/cable.py, tsm/index_.py (MIT, xieguaiwu/tsm)
 * so the PWA can parse the relayed MND/MODA pages client-side with the SAME
 * logic the Python CLI uses. Verified against the repo's test fixtures by
 * pwa/tests/run_tests.mjs (Python output vs JS output).
 *
 * Environments: browser (window.TSM) and node (module.exports).
 */
(function (root) {
  "use strict";

  var BASE_URL = "https://www.mnd.gov.tw";
  var LIST_URL = BASE_URL + "/PublishTable.aspx?Types=%E5%8D%B3%E6%99%82%E8%BB%8D%E4%BA%8B%E5%8B%95%E6%85%8B&title=%E5%9C%8B%E9%98%B2%E6%B6%88%E6%81%AF";
  var MODA_URL = "https://moda.gov.tw/major-policies/subseacable/fault/1749";

  var CABLE_NAME_TO_SLUG = {
    "EAC1": "eac-c2c", "EAC2": "eac-c2c", "C2C": "eac-c2c",
    "東亞交匯一號": "eac-c2c", "東亞交匯二號": "eac-c2c", "市通市": "eac-c2c",
    "APCN2": "apcn-2", "亞太網路二號": "apcn-2",
    "APG": "asia-pacific-gateway-apg", "亞太閘道": "asia-pacific-gateway-apg",
    "亞太直達海纜": "asia-pacific-gateway-apg",
    "SJC2": "southeast-asia-japan-cable-2-sjc2", "東南亞日本二號": "southeast-asia-japan-cable-2-sjc2",
    "SJC": "southeast-asia-japan-cable-sjc",
    "PLCN": "pacific-light-cable-network-plcn", "太平洋光纜": "pacific-light-cable-network-plcn",
    "TPE": "trans-pacific-express-tpe-cable-system", "跨太平洋快線": "trans-pacific-express-tpe-cable-system",
    "FNAL": "flag-north-asia-loopreach-north-asia-loop",
    "RNAL": "flag-north-asia-loopreach-north-asia-loop",
    "北亞光纜": "flag-north-asia-loopreach-north-asia-loop", "北亞海纜": "flag-north-asia-loopreach-north-asia-loop",
    "FEA": "flag-europe-asia-fea",
    "TSE-1": "taiwan-strait-express-1-tse-1", "TSE1": "taiwan-strait-express-1-tse-1",
    "海峽光纜一號": "taiwan-strait-express-1-tse-1", "海峽光纜": "taiwan-strait-express-1-tse-1",
    "NCP": "new-cross-pacific-ncp-cable-system",
    "FASTER": "faster", "ADC": "asia-direct-cable-adc",
    "SMW3": "seamewe-3", "SEAMEWE3": "seamewe-3", "SEA-ME-WE 3": "seamewe-3",
    "H2": "h2-cable", "HKA": "hong-kong-americas-hka",
    "TGN-IA": "tata-tgn-intra-asia-tgn-ia",
    "海峽": "cross-straits-cable-network", "CAP-1": "cap-1", "CAP1": "cap-1",
    "Apricot": "new-cross-pacific-ncp-cable-system", "杏子海纜": "new-cross-pacific-ncp-cable-system",
    "杏子": "new-cross-pacific-ncp-cable-system",
    "TDM2": "cross-straits-cable-network", "TDM3": "cross-straits-cable-network",
    "TM3": "cross-straits-cable-network", "臺馬二號": "cross-straits-cable-network",
    "臺馬三號": "cross-straits-cable-network", "台馬二號": "cross-straits-cable-network",
    "台馬三號": "cross-straits-cable-network"
  };

  // ── GZEI constants (docs/formula.md is the single truth source) ──
  var W = { air: 0.40, crossed: 0.15, naval: 0.20, sea: 0.15, month: 0.10 };
  var AIR_SATURATION = 25;
  var CROSSED_SATURATION = 15;
  var NAVAL_SATURATION = 5;
  var MONTH_WINDOW_SCORES = {1:0.5,2:1.0,3:5.5,4:9.0,5:7.5,6:3.0,7:1.0,8:1.5,9:4.5,10:8.0,11:3.0,12:1.0};

  function urljoin(base, path) {
    if (!path) return "";
    if (/^https?:\/\//i.test(path)) return path;
    return path.charAt(0) === "/" ? base + path : base + "/" + path;
  }

  var ENTITIES = {"&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"',
                  "&#39;": "'", "&apos;": "'", "&nbsp;": " "};
  function decodeEntities(s) {
    return s.replace(/&(amp|lt|gt|quot|#39|apos|nbsp);/g, function (m, k) {
      return ENTITIES["&" + k];
    });
  }

  /* Port of mnd._TextExtractor + html_to_text: text nodes (script/style
   * content dropped), each stripped, joined by "\n"; plus img src list. */
  function htmlToText(html) {
    var imgs = [];
    var imgRe = /<img[^>]*\ssrc=["']([^"']+)["']/gi;
    var m;
    while ((m = imgRe.exec(html)) !== null) imgs.push(m[1]);
    var body = html
      .replace(/<script[\s\S]*?<\/script>/gi, " ")
      .replace(/<style[\s\S]*?<\/style>/gi, " ");
    var parts = body.split(/<[^>]*>/)
      .map(function (t) { return decodeEntities(t).trim(); })
      .filter(function (t) { return t.length > 0; });
    return { text: parts.join("\n"), imgs: imgs };
  }

  /* ── MND parsing (port of mnd.parse_roc_date_compact / parse_list_page /
   *    parse_detail_page) ── */

  function parseRocDateCompact(dateStr) {
    var p = String(dateStr).trim().split(".");
    if (p.length !== 3) return "";
    var y = parseInt(p[0], 10) + 1911;
    var mo = parseInt(p[1], 10), d = parseInt(p[2], 10);
    if (isNaN(y) || isNaN(mo) || isNaN(d)) return "";
    return y + "-" + String(mo).padStart(2, "0") + "-" + String(d).padStart(2, "0");
  }

  function parseListPage(html) {
    var reports = [];
    var re = /href="([^"]*news\/plaact\/(\d+)[^"]*)"/g;
    var m;
    while ((m = re.exec(html)) !== null) {
      var url = m[1], reportId = m[2];
      var dateStr = "";
      var window = html.slice(Math.max(0, m.index - 200), m.index + m[0].length + 200);
      var dm = window.match(/(\d{2,3}\.\d{1,2}\.\d{1,2})/);
      if (dm) dateStr = parseRocDateCompact(dm[1]);
      reports.push({ id: reportId, date: dateStr, url: url });
    }
    return reports;
  }

  function parseDetailPage(html) {
    var xt = htmlToText(html);
    var squashed = xt.text.replace(/\s+/g, "");   // counts may be split by tags

    var pm = squashed.match(
      /(\d+)年(\d+)月(\d+)日[^至]*0600時至(?:(\d+)年)?(\d+)月(\d+)日[^0-9]*0600時/);
    if (!pm) throw new Error("Cannot find date period in detail page");
    var startYear = parseInt(pm[1], 10);
    var endYear = pm[4] ? parseInt(pm[4], 10) : startYear;
    var endMonth = parseInt(pm[5], 10), endDay = parseInt(pm[6], 10);
    var endDate = String(endYear + 1911).padStart(4, "0") + "-" +
      String(endMonth).padStart(2, "0") + "-" + String(endDay).padStart(2, "0");

    var am = squashed.match(/共機(\d+)架次/);
    var aircraftTotal = am ? parseInt(am[1], 10) : 0;

    var mm = squashed.match(/逾越(?:海峽)?中線[^（(）)0-9]*(\d+)架次/);
    var crossedMedian = mm ? parseInt(mm[1], 10) : 0;

    var adm = squashed.match(/進入[^0-9]*空域(\d+)架次/);
    var enteredAdiz = adm ? parseInt(adm[1], 10) : crossedMedian;

    var adizRegions = [];
    ["北部", "中部", "西南"].forEach(function (label, i) {
      if (squashed.indexOf(label) >= 0 && squashed.indexOf("空域") >= 0)
        adizRegions.push(["north", "central", "southwest"][i]);
    });
    if ((squashed.indexOf("東南") >= 0 || squashed.indexOf("東部") >= 0) &&
        squashed.indexOf("空域") >= 0) adizRegions.push("southeast");
    if (/(南部(?!.*西南))/.test(squashed) && squashed.indexOf("空域") >= 0)
      adizRegions.push("south");

    var nm = squashed.match(/共艦(\d+)艘/);
    var om = squashed.match(/公務船(\d+)艘/);

    var mapImageUrl = "";
    for (var i = 0; i < xt.imgs.length; i++) {
      var src = xt.imgs[i];
      if (src.indexOf("NewUpload") >= 0 && /\.jpe?g/i.test(src)) {
        mapImageUrl = src;
        break;
      }
    }

    return {
      date: endDate,
      aircraft_total: aircraftTotal,
      crossed_median: crossedMedian,
      entered_adiz: enteredAdiz,
      adiz_regions: adizRegions,
      vessels_naval: nm ? parseInt(nm[1], 10) : 0,
      vessels_official: om ? parseInt(om[1], 10) : 0,
      map_image_url: mapImageUrl ? urljoin(BASE_URL, mapImageUrl) : ""
    };
  }

  /* Fetch newest n_days reports through relay(url). Same crawl as
   * mnd.fetch_latest: list page first, then detail pages. */
  function fetchLatestMnd(nDays, relay) {
    nDays = Math.max(1, Math.min(nDays | 0 || 3, 30));
    return fetch(relay(LIST_URL)).then(function (r) {
      if (!r.ok) throw new Error("MND site HTTP " + r.status);
      return r.text();
    }).then(function (listHtml) {
      var entries = parseListPage(listHtml).slice(0, nDays);
      return Promise.all(entries.map(function (e) {
        return fetch(relay(urljoin(BASE_URL, e.url))).then(function (r) {
          return r.text();
        }).then(function (detailHtml) {
          try {
            var report = parseDetailPage(detailHtml);
            report.report_id = e.id;
            return report;
          } catch (_) { return null; }
        });
      }));
    }).then(function (rows) {
      return rows.filter(Boolean);
    });
  }

  /* ── MODA submarine-cable parsing (port of cable.py) ── */

  /* State-machine table parser (port of _TableParser), regex tag walk. */
  function extractRows(tableHtml) {
    var rows = [], row = null, cell = null, depth = 0;
    var re = /<(\/?)([a-zA-Z]+)[^>]*>/g, m, idx = 0;
    while ((m = re.exec(tableHtml)) !== null) {
      var data = tableHtml.slice(idx, m.index);
      idx = re.lastIndex;
      if (cell !== null && data) cell.push(data);
      var closing = m[1] === "/", tag = m[2].toLowerCase();
      if (tag === "table") depth += closing ? -1 : 1;
      else if (closing && (tag === "td" || tag === "th")) {
        if (cell !== null && row) {
          row.push(cell.join("").replace(/\s+/g, " ").trim());
          cell = null;
        }
      } else if (closing && tag === "tr") {
        if (row !== null) { rows.push(row); row = null; }
      } else if (!closing) {
        if (tag === "tr" && depth > 0 && row === null) row = [];
        else if ((tag === "td" || tag === "th") && row !== null && cell === null) cell = [];
      }
    }
    return rows;
  }

  function parseTableRows(html) {
    var tables = html.match(/<table[\s\S]*?<\/table>/gi) || [];
    if (!tables.length) return [];
    var best = tables.sort(function (a, b) { return b.length - a.length; })[0];
    return extractRows(best).filter(function (r) {
      return r.some(function (c) { return c; });
    });
  }

  function rocToIso(s) {
    var parts = String(s).trim().split("/");
    if (parts.length === 3) {
      var y = parseInt(parts[0], 10), mo = parseInt(parts[1], 10), d = parseInt(parts[2], 10);
      if (!isNaN(y) && !isNaN(mo) && !isNaN(d))
        return (y + 1911) + "-" + String(mo).padStart(2, "0") + "-" + String(d).padStart(2, "0");
    }
    return "";
  }

  function determineStatus(faultDesc, repairDateStr) {
    if (faultDesc.indexOf("已修復") >= 0 || faultDesc.indexOf("修復完成") >= 0)
      return "repaired";
    if (repairDateStr) {
      var t = Date.parse(repairDateStr + "T00:00:00");
      if (!isNaN(t) && t < Date.now()) return "repaired";
    }
    return "fault";
  }

  function extractSegment(nameZh) {
    var m = nameZh.match(/[（(]\s*([A-Za-z0-9\-\/ ]+?)\s*[）)]/);
    if (m) return m[1].trim();
    m = nameZh.match(/([A-Z][A-Z0-9\-]+)/);
    return m ? m[1] : nameZh.trim();
  }

  function resolveSlug(nameZh, segment) {
    for (var key in CABLE_NAME_TO_SLUG) {
      if (segment.indexOf(key) >= 0) return CABLE_NAME_TO_SLUG[key];
    }
    for (var key2 in CABLE_NAME_TO_SLUG) {
      if (nameZh.indexOf(key2) >= 0) return CABLE_NAME_TO_SLUG[key2];
    }
    return "";
  }

  function parseFaults(html) {
    var rows = parseTableRows(html);
    var faults = [], current = null;
    rows.forEach(function (cells) {
      if (cells.length < 2 || !cells[0]) return;
      if (cells.length >= 5 && /^\d+$/.test(cells[0])) {
        var cableName = cells[1];
        var segment = extractSegment(cableName);
        var nameZh = cableName.replace(/[（(][A-Za-z0-9\-\/ ]+[）)]/g, "").trim();
        nameZh = nameZh.replace(/海纜系統$/, "海纜");
        var faultDate = rocToIso(cells[2]);
        var estRepair = cells.length > 5 ? rocToIso(cells[5]) : "";
        var status = determineStatus(cells[3], estRepair);
        current = {
          segment: segment, name_zh: nameZh,
          slug: resolveSlug(nameZh, segment),
          status: status, fault_date: faultDate,
          description_zh: cells[3],
          alt_route: cells.length > 4 ? cells[4] : "",
          estimated_repair: status === "fault" ? estRepair : null,
          repair_date: status === "repaired" ? estRepair : null
        };
        faults.push(current);
      } else if (cells.length >= 3 && current) {
        var faultDate2 = rocToIso(cells[0]);
        var estRepair2 = cells.length > 3 ? rocToIso(cells[3]) : "";
        var status2 = determineStatus(cells[1], estRepair2);
        faults.push({
          segment: current.segment, name_zh: current.name_zh,
          slug: current.slug, status: status2,
          fault_date: faultDate2, description_zh: cells[1],
          alt_route: cells.length > 2 ? cells[2] : "",
          estimated_repair: status2 === "fault" ? estRepair2 : null,
          repair_date: status2 === "repaired" ? estRepair2 : null
        });
      }
    });
    return faults;
  }

  /* ── GZEI (port of index_.clamp01 / level_of / compute) ── */

  function clamp01(x) { return Math.min(1.0, Math.max(0.0, x)); }

  function levelOf(g) {
    if (g >= 85) return "极高";
    if (g >= 70) return "高";
    if (g >= 50) return "中";
    if (g >= 30) return "中低";
    return "低";
  }

  function wkey(partName) {
    return { crossed_norm: "crossed", naval_notam_norm: "naval",
             sea_state_invasion_favor: "sea", month_factor: "month" }[partName]
           || "air";
  }

  /* components: {air_norm, crossed_norm, naval_notam_norm,
   *              sea_state_invasion_favor, month_factor (0-1 floats),
   *              zones_present, air_fallback (bools)} */
  function computeGzei(components) {
    var zonesOk = !!components.zones_present;
    var parts = {};
    ["air_norm", "crossed_norm", "naval_notam_norm",
     "sea_state_invasion_favor", "month_factor"].forEach(function (name) {
      if (name === "naval_notam_norm" && !zonesOk) {
        parts[name] = { value: 0.0, weight: W.naval, status: "UNAVAIL" };
        return;
      }
      parts[name] = { value: clamp01(components[name] || 0.0),
                      weight: W[wkey(name)], status: "OK" };
    });
    var total = 0;
    Object.keys(parts).forEach(function (k) {
      total += parts[k].weight * parts[k].value;
    });
    var gzei = Math.round(100.0 * total * 10) / 10;
    var airFallback = !!components.air_fallback;
    var confidence = (zonesOk && !airFallback) ? "medium" : "low";
    return { gzei: gzei, level: levelOf(gzei), parts: parts, confidence: confidence };
  }

  var TSM = {
    BASE_URL: BASE_URL, LIST_URL: LIST_URL, MODA_URL: MODA_URL,
    CABLE_NAME_TO_SLUG: CABLE_NAME_TO_SLUG,
    MONTH_WINDOW_SCORES: MONTH_WINDOW_SCORES,
    AIR_SATURATION: AIR_SATURATION, CROSSED_SATURATION: CROSSED_SATURATION,
    NAVAL_SATURATION: NAVAL_SATURATION,
    urljoin: urljoin, htmlToText: htmlToText,
    parseRocDateCompact: parseRocDateCompact,
    parseListPage: parseListPage, parseDetailPage: parseDetailPage,
    fetchLatestMnd: fetchLatestMnd,
    extractRows: extractRows, parseTableRows: parseTableRows,
    rocToIso: rocToIso, determineStatus: determineStatus,
    parseFaults: parseFaults,
    clamp01: clamp01, levelOf: levelOf, computeGzei: computeGzei
  };

  if (typeof module !== "undefined" && module.exports) module.exports = TSM;
  else root.TSM = TSM;
})(typeof window !== "undefined" ? window : globalThis);
