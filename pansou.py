# -*- coding: utf-8 -*-
# 盘搜 (PanSou) py源 - 神秘壳 Arcane mod beta174 用
# 搜索: PanSou 公共实例 https://so.252035.xyz (fish2018/pansou 开源, MIT)
#       备用 https://pansou.app ; ext 可传 {"api":"https://你的实例","quark_cookie":"..."}
# 播放: 夸克分享免登预览直链 (QuarkDrive 逻辑源自 Lan 提供的免扫网盘包, 作者:最后的夏天)
#       115/阿里/百度等只列分享链接, 需转存到自己账号后播, 本源不带账号
import base64
import json
import re
import time
from urllib.parse import quote

import requests
try:
    from base.spider import Spider
except ImportError:
    class Spider(object):
        def init(self, extend=""):
            pass

PC_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
         "(KHTML, like Gecko) uc-cloud-drive/2.5.20 Chrome/100.0.4896.160 Electron/18.3.5.4-b478491100 "
         "Safari/537.36 Channel/pckk_other_ch")
GUEST_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
VIDEO_EXT = ('.mp4', '.mkv', '.ts', '.iso', '.rmvb', '.avi', '.mov', '.mpeg', '.mpg',
             '.wmv', '.3gp', '.asf', '.m4v', '.flv', '.vob', '.strm', '.tp', '.f4v',
             '.webm', '.m2ts', '.ogv')
PANSOU_APIS = ["https://so.252035.xyz", "https://pansou.app"]
TYPE_NAME = {"quark": "夸克", "115": "115", "aliyun": "阿里", "baidu": "百度",
             "uc": "UC", "xunlei": "迅雷", "123": "123", "tianyi": "天翼",
             "magnet": "磁力", "pikpak": "PikPak", "mobile": "移动", "guangya": "光鸭"}

class QuarkDrive:
    PC_API = "https://drive-pc.quark.cn/1/clouddrive"
    RICH_PREVIEW_URL = "https://drive.quark.cn/1/clouddrive/share/sharepage/rich_text/preview"
    VIDEO_ATTEMPTS = [
        ("https://drive.quark.cn/1/clouddrive", "h5", "https://vt.quark.cn"),
        ("https://drive.quark.cn/1/clouddrive", "pc", "https://pan.quark.cn"),
        ("https://drive-h.quark.cn/1/clouddrive", "h5", "https://pan.quark.cn"),
    ]
    SHARE_RE = re.compile(r"https?://pan\.quark\.cn/s/([0-9a-zA-Z]+)")
    DL_PR = "pc"

    def __init__(self, cookie=""):
        self.cookie = cookie
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": PC_UA if cookie else GUEST_UA,
            "Referer": "https://pan.quark.cn/",
            "Accept": "application/json, text/plain, */*",
        })
        self._stoken_cache = {}

    @staticmethod
    def _parse_share(share_url, passcode=""):
        s = (share_url or "").strip()
        m = QuarkDrive.SHARE_RE.search(s)
        if not m:
            return "", ""
        pwd_id = m.group(1)
        url_pwd = ""
        if "pwd=" in s:
            url_pwd = s.split("pwd=", 1)[1].split("&", 1)[0].split("#", 1)[0]
        return pwd_id, (passcode or url_pwd or "")

    def _headers(self):
        h = {
            "Referer": "https://pan.quark.cn/",
            "User-Agent": PC_UA if self.cookie else GUEST_UA,
            "Accept": "application/json, text/plain, */*",
        }
        if self.cookie:
            h["Cookie"] = self.cookie
        return h

    def _cdn_clean_headers(self):
        return {"User-Agent": GUEST_UA, "Accept": "*/*", "Accept-Encoding": "identity"}

    def cookie_header(self):
        parts = []
        ck = getattr(self.session, "cookies", None)
        try:
            if isinstance(ck, dict):
                parts += ["%s=%s" % (k, v) for k, v in ck.items()]
            else:
                for c in ck:
                    parts.append("%s=%s" % (c.name, c.value))
        except Exception:
            pass
        if self.cookie:
            parts.append(self.cookie)
        return "; ".join(parts)

    def _post_json(self, url, body, headers=None, timeout=20):
        hdrs = {"User-Agent": PC_UA if self.cookie else GUEST_UA,
                "Content-Type": "application/json; charset=utf-8"}
        if headers:
            hdrs.update(headers)
        resp = self.session.post(url, json=body, headers=hdrs, timeout=timeout)
        resp.encoding = "utf-8"
        return resp.text

    def share_token(self, pwd_id, passcode=""):
        url = f"{self.PC_API}/share/sharepage/token?__t={int(time.time() * 1000)}"
        body = {"pwd_id": pwd_id, "passcode": passcode or ""}
        try:
            text = self._post_json(url, body, self._headers())
            data = json.loads(text)
        except Exception:
            return {}, ""
        if data.get("code") != 0:
            return data, ""
        stoken = (data.get("data") or {}).get("stoken", "")
        if stoken:
            self._stoken_cache[pwd_id] = stoken
        return data, stoken

    def _get_stoken(self, pwd_id, passcode=""):
        if pwd_id in self._stoken_cache:
            return self._stoken_cache[pwd_id]
        _, stoken = self.share_token(pwd_id, passcode)
        return stoken

    def list_videos(self, share_url, passcode="", limit=0):
        pwd_id, pc = self._parse_share(share_url, passcode)
        if not pwd_id:
            return []
        try:
            stoken = self._get_stoken(pwd_id, pc)
        except Exception:
            return []
        if not stoken:
            return []
        out = []
        self._walk(pwd_id, stoken, "0", out, depth=0, limit=limit, pdir_token="")
        return out

    def _walk(self, pwd_id, stoken, pdir_fid, out, depth, limit=0, pdir_token=""):
        if depth > 12 or (limit and len(out) >= limit):
            return
        page = 1
        while True:
            params = {
                "pr": "ucpro", "fr": "pc",
                "pwd_id": pwd_id, "stoken": stoken,
                "pdir_fid": pdir_fid, "force": 0,
                "_fetch_banner": 0, "_fetch_share": 0, "_fetch_total": 1,
                "_sort": "file_type:asc,file_name:asc",
                "share_fid_token": pdir_token,
                "_page": page, "_size": 50,
            }
            try:
                r = self.session.get(f"{self.PC_API}/share/sharepage/detail",
                                     params=params, headers=self._headers(), timeout=15)
                r.encoding = "utf-8"
                data = r.json()
            except Exception:
                break
            if data.get("code") != 0:
                break
            items = (data.get("data") or {}).get("list") or []
            if not items:
                break
            for it in items:
                is_dir = bool(it.get("dir")) or it.get("file_type") == 0
                if is_dir:
                    self._walk(pwd_id, stoken, it.get("fid", "0"), out, depth + 1,
                               limit, pdir_token=it.get("share_fid_token", "") or "")
                else:
                    fname = it.get("file_name", "未命名")
                    is_video = (it.get("category") in (1, 2)
                                or fname.lower().endswith(VIDEO_EXT))
                    if (it.get("file") or it.get("file_type") == 1) and is_video:
                        out.append({"fid": it.get("fid", ""),
                                    "file_name": fname,
                                    "size": it.get("size", 0) or 0,
                                    "share_fid_token": it.get("share_fid_token", "") or "",
                                    "pwd_id": pwd_id, "stoken": stoken})
                if limit and len(out) >= limit:
                    return
            meta = data.get("metadata") or {}
            size = meta.get("_size", 50)
            count = meta.get("_count", len(items))
            total = meta.get("_total", len(items))
            if count < size or page * size >= total:
                break
            page += 1

    @staticmethod
    def _iter_video_urls(data):
        if isinstance(data, dict):
            for v in data.values():
                yield from QuarkDrive._iter_video_urls(v)
        elif isinstance(data, list):
            for v in data:
                yield from QuarkDrive._iter_video_urls(v)
        elif isinstance(data, str) and data.startswith("http"):
            yield data

    def _rich_preview(self, pwd_id, stoken, fid, fid_token):
        headers = {
            "User-Agent": GUEST_UA,
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://vt.quark.cn/",
            "Origin": "https://vt.quark.cn",
            "x-clouddrive-st": "null",
        }
        params = {
            "fid": fid, "fid_token": fid_token,
            "fr": "h5", "pr": "ucpro",
            "pwd_id": pwd_id, "stoken": stoken,
        }
        try:
            r = self.session.get(self.RICH_PREVIEW_URL, params=params,
                                 headers=headers, timeout=15)
            if "text/html" in r.headers.get("Content-Type", "").lower():
                return ""
            d = r.json()
            if d.get("code") != 0:
                return ""
            return (d.get("data") or {}).get("download_url") or ""
        except Exception:
            return ""

    def _video_preview(self, pwd_id, stoken, fid, fid_token):
        fallback_m3u8 = ""
        for base, fr, site in self.VIDEO_ATTEMPTS:
            headers = {
                "User-Agent": GUEST_UA,
                "Accept": "application/json, text/plain, */*",
                "Referer": site + "/",
                "Origin": site,
                "x-clouddrive-st": "null",
            }
            params = {
                "fid": fid, "fid_token": fid_token,
                "fr": fr, "pr": "ucpro",
                "pwd_id": pwd_id, "stoken": stoken,
                "resolution": "low,normal,high,super,2k,4k",
                "supports": "fmp4,m3u8,dolby_vision",
            }
            try:
                r = self.session.get(base + "/share/sharepage/video/preview",
                                     params=params, headers=headers, timeout=15)
                if "text/html" in r.headers.get("Content-Type", "").lower():
                    continue
                d = r.json()
                if d.get("code") != 0:
                    continue
                data = d.get("data") or {}
                for v in self._iter_video_urls(data):
                    if "drive.quark.cn" in v or "dl-c-" in v:
                        if ".m3u8" not in v.lower():
                            return v
                        if not fallback_m3u8:
                            fallback_m3u8 = v
            except Exception:
                continue
        return fallback_m3u8

    def _warm_session(self, pwd_id, stoken):
        names = set()
        ck = getattr(self.session, "cookies", None)
        try:
            if isinstance(ck, dict):
                names = set(ck.keys())
            else:
                names = {c.name for c in ck}
        except Exception:
            pass
        if "__pugs" in names:
            return
        try:
            self._walk(pwd_id, stoken, "0", [], depth=0, limit=1)
        except Exception:
            pass

    def _file_download(self, pwd_id, stoken, fid, fid_token):
        self._warm_session(pwd_id, stoken)
        body = {"fids": [fid], "fids_token": [fid_token], "pwd_id": pwd_id, "stoken": stoken}
        url = f"{self.PC_API}/file/download?pr={self.DL_PR}&fr=pc"
        try:
            text = self._post_json(url, body, self._headers())
            data = json.loads(text)
        except Exception:
            return {}
        arr = data.get("data") or []
        if not arr:
            return {}
        it = arr[0]
        dl = it.get("download_url", "") or ""
        if not dl:
            return {}
        h = {"User-Agent": PC_UA, "Accept-Encoding": "identity", "Referer": "https://pan.quark.cn"}
        ck = self.cookie_header()
        if ck:
            h["Cookie"] = ck
        return {"url": dl, "size": int(it.get("size") or 0),
                "name": it.get("file_name", ""), "headers": h}

    def download_info(self, pwd_id, fid, fid_token):
        try:
            stoken = self._get_stoken(pwd_id) or ""
        except Exception:
            stoken = ""
        if not stoken:
            return {}
        if self.cookie:
            res = self._file_download(pwd_id, stoken, fid, fid_token)
            if res.get("url"):
                return res
        dl = self._rich_preview(pwd_id, stoken, fid, fid_token)
        if not dl:
            dl = self._video_preview(pwd_id, stoken, fid, fid_token)
        if dl:
            return {"url": dl, "size": 0, "name": "", "headers": self._cdn_clean_headers()}
        if not self.cookie:
            return self._file_download(pwd_id, stoken, fid, fid_token)
        return {}

    def download_url_anon(self, pwd_id, fid, fid_token):
        return self.download_info(pwd_id, fid, fid_token).get("url", "") or ""

    def play_anonymous(self, pwd_id, fid, fid_token):
        info = self.download_info(pwd_id, fid, fid_token)
        dl = info.get("url", "") or ""
        if not dl:
            return {"parse": 0, "url": "", "header": self._headers()}
        return {"parse": 0, "url": dl, "header": info.get("headers") or self._cdn_clean_headers()}

    def stream_alive(self, dl, timeout=6, headers=None):
        if not dl:
            return False
        h = dict(headers or self._cdn_clean_headers())
        h["Range"] = "bytes=0-0"
        try:
            try:
                r = requests.get(dl, headers=h, stream=True, timeout=timeout)
            except TypeError:
                r = requests.get(dl, headers=h, timeout=timeout)
            ok = r.status_code in (200, 206)
            try:
                r.close()
            except Exception:
                pass
            return ok
        except Exception:
            return False



class Spider(Spider):
    def getName(self):
        return "盘搜"

    def init(self, extend=""):
        self.apis = list(PANSOU_APIS)
        cookie = ""
        try:
            ext = json.loads(extend) if isinstance(extend, str) and extend.strip().startswith("{") else {}
            if ext.get("api"):
                self.apis = [ext["api"].rstrip("/")] + self.apis
            cookie = ext.get("quark_cookie", "") or ""
        except Exception:
            pass
        self.quark = QuarkDrive(cookie)

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|mkv)(\?|$)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    # ---------- PanSou 搜索 ----------
    def _pansou(self, kw, cloud_types=""):
        """公共实例是异步快照: 首查可能 pending, 带结果少就等几秒重查, 最多约25秒"""
        best = []
        for api in self.apis:
            deadline = time.time() + 25
            while True:
                try:
                    params = {"kw": kw, "res": "all"}
                    if cloud_types:
                        params["cloud_types"] = cloud_types
                    r = requests.get(api + "/api/search", params=params,
                                     headers={"User-Agent": GUEST_UA}, timeout=30)
                    if r.status_code != 200:
                        break
                    data = (r.json() or {}).get("data") or {}
                    results = data.get("results") or []
                    if len(results) > len(best):
                        best = results
                    if not data.get("pending_sources") or time.time() > deadline:
                        break
                    time.sleep(4)
                except Exception:
                    break
            if best:
                return best
        return best

    def _to_vods(self, results, kw):
        vods, seen = [], set()
        kw_low = (kw or "").lower()
        for it in results:
            links = it.get("links") or []
            if not links:
                continue
            title = (it.get("title") or it.get("content") or "").strip()
            if not title:
                title = (links[0].get("work_title") or "未命名").strip()
            # 相关度: 标题含关键词优先, 不含的排后面但不丢
            if re.search(r"\.(txt|epub|pdf|mobi|azw3)$", title, re.I):
                continue
            rel = 0 if kw_low and kw_low in title.lower() else 1
            for lk in links:
                url = lk.get("url") or ""
                if not url or url in seen:
                    continue
                seen.add(url)
                typ = lk.get("type") or "others"
                payload = {"t": title, "type": typ, "url": url,
                           "pwd": lk.get("password") or ""}
                vid = "PS@" + base64.urlsafe_b64encode(
                    json.dumps(payload, ensure_ascii=False).encode()).decode()
                vods.append({"vod_id": vid, "vod_name": title, "vod_pic": "",
                             "vod_remarks": TYPE_NAME.get(typ, typ) +
                             (" · 可直接播" if typ == "quark" else " · 需转存"),
                             "_rel": rel * 2 + (0 if typ == "quark" else 1)})
        vods.sort(key=lambda v: v.pop("_rel"))
        return vods[:100]

    def homeContent(self, filter):
        classes = [{"type_id": t, "type_name": n} for t, n in
                   [("quark", "夸克可播"), ("115", "115"), ("aliyun", "阿里"),
                    ("baidu", "百度"), ("magnet", "磁力")]]
        return {"class": classes}

    def homeVideoContent(self):
        return {"list": self._to_vods(self._pansou("4K", "quark"), "4K")[:20]}

    def categoryContent(self, tid, pg, filter, extend):
        # 分类页用热门词示例, 真正用法是搜索
        kw = (extend or {}).get("kw") or "电影"
        return {"list": self._to_vods(self._pansou(kw, tid), kw),
                "page": 1, "pagecount": 1, "limit": 100, "total": 100}

    def searchContent(self, key, quick, pg="1"):
        return {"list": self._to_vods(
            self._pansou(key, "quark,115,aliyun,baidu,uc,123,xunlei,magnet"), key)}

    # ---------- 详情/播放 ----------
    def detailContent(self, array):
        if not array:
            return {"list": []}
        vid = array[0]
        try:
            payload = json.loads(base64.urlsafe_b64decode(vid[3:].encode()).decode())
        except Exception:
            return {"list": []}
        title, typ, url, pwd = payload["t"], payload["type"], payload["url"], payload.get("pwd", "")
        if typ == "quark":
            try:
                items = self.quark.list_videos(url, pwd, limit=500)
            except Exception:
                items = []
            if items:
                eps = []
                for i, it in enumerate(items):
                    name = re.sub(r"[$#]", " ", it["file_name"])
                    eps.append("%s$Q~%s__%s+%s+%s" % (name, name, it["fid"],
                                                       it["pwd_id"], it["share_fid_token"]))
                return {"list": [{"vod_id": vid, "vod_name": title, "vod_pic": "",
                                  "vod_content": "夸克分享: " + url,
                                  "vod_play_from": "夸克免登",
                                  "vod_play_url": "#".join(eps)}]}
            return {"list": [{"vod_id": vid, "vod_name": title, "vod_pic": "",
                              "vod_content": "夸克分享: " + url,
                              "vod_play_from": "提示",
                              "vod_play_url": "分享已失效或无视频文件,换一条$none"}]}
        # 非夸克: 只给分享链接, 壳里点开嗅探/推送, 或复制去转存
        link = url + ((" 提取码:" + pwd) if pwd else "")
        return {"list": [{"vod_id": vid, "vod_name": title, "vod_pic": "",
                          "vod_content": "%s分享(需转存到自己账号后播放): %s" %
                                         (TYPE_NAME.get(typ, typ), link),
                          "vod_play_from": TYPE_NAME.get(typ, typ) + "分享链接",
                          "vod_play_url": "打开分享$%s" % url}]}

    def playerContent(self, flag, play_id, vipFlags):
        if play_id == "none":
            return {"parse": 0, "msg": "该分享不可用,换一条"}
        if play_id.startswith("Q~"):
            try:
                rest = play_id[2:]
                head, pwd_id, fid_token = rest.rsplit("+", 2)
                fid = head.split("__", 1)[-1]
                info = self.quark.download_info(pwd_id, fid, fid_token)
                if not info.get("url"):
                    for it in self.quark.list_videos("https://pan.quark.cn/s/" + pwd_id, limit=300):
                        if it.get("fid") == fid:
                            info = self.quark.download_info(pwd_id, fid, it["share_fid_token"])
                            break
                if info.get("url"):
                    return {"parse": 0, "url": info["url"],
                            "header": info.get("headers") or self.quark._cdn_clean_headers()}
            except Exception as e:
                return {"parse": 0, "msg": "夸克解析失败: %s" % e}
            return {"parse": 0, "msg": "夸克直链获取失败,重试或换集"}
        if play_id.startswith("http"):
            return {"parse": 1, "url": play_id}
        return {"parse": 0, "msg": "无法识别的播放地址"}

    def localProxy(self, params):
        return []
