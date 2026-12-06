#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shlwapi.h>
#include <wtsapi32.h>
#include <wrl.h>
#include <wrl/event.h>
#include "WebView2.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

#include "embedded_assets.h"
#include "inflate.h"
#include "resource.h"

using Microsoft::WRL::Callback;
using Microsoft::WRL::ComPtr;

namespace {

constexpr wchar_t kMutexName[] = L"Local\\EdgerunnersSvgLiveWallpaper_SingleInstance";
constexpr wchar_t kSignalName[] = L"Local\\EdgerunnersSvgLiveWallpaper_Signal";
constexpr wchar_t kRunRegPath[] = L"Software\\Microsoft\\Windows\\CurrentVersion\\Run";
constexpr wchar_t kRunValueName[] = L"EdgerunnersSvgLiveWallpaper";
constexpr wchar_t kAppDataFolder[] = L"EdgerunnersSvgWallpaper";

constexpr UINT WM_TRAYICON = WM_APP + 1;
constexpr UINT WM_IPC_COMMAND = WM_APP + 2;

constexpr UINT_PTR TIMER_CURSOR = 1;
constexpr UINT_PTR TIMER_WATCHDOG = 2;

constexpr UINT IDM_TOGGLE_ENABLED = 1001;
constexpr UINT IDM_TOGGLE_PARALLAX = 1002;
constexpr UINT IDM_TOGGLE_MICRO = 1003;
constexpr UINT IDM_STRENGTH_LOW = 1004;
constexpr UINT IDM_STRENGTH_STD = 1005;
constexpr UINT IDM_STRENGTH_HIGH = 1006;
constexpr UINT IDM_AUTOSTART = 1007;
constexpr UINT IDM_REATTACH = 1008;
constexpr UINT IDM_OPEN_BROWSER = 1009;
constexpr UINT IDM_EXIT = 1010;

std::wstring Utf8ToWide(const std::string& utf8) {
    if (utf8.empty()) return {};
    int needed = MultiByteToWideChar(CP_UTF8, 0, utf8.data(), static_cast<int>(utf8.size()), nullptr, 0);
    if (needed <= 0) return {};
    std::wstring out(needed, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, utf8.data(), static_cast<int>(utf8.size()), out.data(), needed);
    return out;
}

std::string WideToUtf8(const std::wstring& wide) {
    if (wide.empty()) return {};
    int needed = WideCharToMultiByte(CP_UTF8, 0, wide.data(), static_cast<int>(wide.size()), nullptr, 0, nullptr, nullptr);
    if (needed <= 0) return {};
    std::string out(needed, '\0');
    WideCharToMultiByte(CP_UTF8, 0, wide.data(), static_cast<int>(wide.size()), out.data(), needed, nullptr, nullptr);
    return out;
}

std::wstring TrimLower(std::wstring s) {
    auto is_ws = [](wchar_t c) { return c == L' ' || c == L'\t' || c == L'\r' || c == L'\n'; };
    while (!s.empty() && is_ws(s.front())) s.erase(s.begin());
    while (!s.empty() && is_ws(s.back())) s.pop_back();
    for (wchar_t& c : s) {
        if (c >= L'A' && c <= L'Z') c = static_cast<wchar_t>(c - L'A' + L'a');
    }
    return s;
}

std::string TrimLowerAscii(std::string s) {
    auto is_ws = [](unsigned char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; };
    while (!s.empty() && is_ws(static_cast<unsigned char>(s.front()))) s.erase(s.begin());
    while (!s.empty() && is_ws(static_cast<unsigned char>(s.back()))) s.pop_back();
    for (char& c : s) {
        if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    }
    return s;
}

std::wstring GetExePath() {
    std::wstring buf(MAX_PATH, L'\0');
    for (;;) {
        DWORD n = GetModuleFileNameW(nullptr, buf.data(), static_cast<DWORD>(buf.size()));
        if (n == 0) return {};
        if (n < buf.size() - 1) {
            buf.resize(n);
            return buf;
        }
        buf.resize(buf.size() * 2);
    }
}

std::wstring GetDirName(const std::wstring& path) {
    size_t pos = path.find_last_of(L"\\/");
    return pos == std::wstring::npos ? L"." : path.substr(0, pos);
}

bool FileExists(const std::wstring& path) {
    DWORD attr = GetFileAttributesW(path.c_str());
    return attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_DIRECTORY) == 0;
}

std::wstring GetLocalDataDir() {
    PWSTR appData = nullptr;
    std::wstring base;
    if (SUCCEEDED(SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &appData)) && appData) {
        base = appData;
        CoTaskMemFree(appData);
    } else {
        base = GetDirName(GetExePath());
    }
    std::wstring dir = base + L"\\" + kAppDataFolder;
    CreateDirectoryW(dir.c_str(), nullptr);
    return dir;
}

bool ReadFileBytes(const std::wstring& path, std::vector<uint8_t>& out) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || sz.QuadPart > 64 * 1024 * 1024) {
        CloseHandle(h);
        return false;
    }
    out.resize(static_cast<size_t>(sz.QuadPart));
    DWORD readBytes = 0;
    bool ok = true;
    if (!out.empty()) {
        ok = ReadFile(h, out.data(), static_cast<DWORD>(out.size()), &readBytes, nullptr) && readBytes == out.size();
    }
    CloseHandle(h);
    return ok;
}

bool WriteFileBytes(const std::wstring& path, const uint8_t* data, size_t len) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD written = 0;
    bool ok = true;
    if (len > 0) {
        ok = WriteFile(h, data, static_cast<DWORD>(len), &written, nullptr) && written == len;
    }
    CloseHandle(h);
    return ok;
}

bool EnsureFileBytes(const std::wstring& path, const std::vector<uint8_t>& expected) {
    std::vector<uint8_t> current;
    if (ReadFileBytes(path, current) && current.size() == expected.size() &&
        (expected.empty() || std::memcmp(current.data(), expected.data(), expected.size()) == 0)) {
        return true;
    }
    return WriteFileBytes(path, expected.data(), expected.size());
}

bool AssembleAndWriteAsset(
    const std::wstring& outPath,
    const std::vector<uint8_t>& sharedBody,
    const uint8_t* preZ, size_t preZLen, size_t preRawLen,
    const uint8_t* sufZ, size_t sufZLen, size_t sufRawLen) {
    std::vector<uint8_t> pre, suf;
    if (!edgerunners_inflate::decompress_raw(preZ, preZLen, preRawLen, pre)) return false;
    if (!edgerunners_inflate::decompress_raw(sufZ, sufZLen, sufRawLen, suf)) return false;

    std::vector<uint8_t> combined;
    combined.reserve(pre.size() + sharedBody.size() + suf.size());
    combined.insert(combined.end(), pre.begin(), pre.end());
    combined.insert(combined.end(), sharedBody.begin(), sharedBody.end());
    combined.insert(combined.end(), suf.begin(), suf.end());
    return EnsureFileBytes(outPath, combined);
}

bool PrepareHtmlAssets(const std::wstring& exeDir, const std::wstring& dataDir, std::wstring& outWallpaperHtml, std::wstring& outPreviewHtml) {
    std::wstring overrideWp = exeDir + L"\\wallpaper.html";
    std::wstring overrideIdx = exeDir + L"\\index.html";
    bool needWp = !FileExists(overrideWp);
    bool needIdx = !FileExists(overrideIdx);

    std::vector<uint8_t> sharedBody;
    if (needWp || needIdx) {
        if (!edgerunners_inflate::decompress_raw(kSharedSvgBodyZ, kSharedSvgBodyZ_len, kSharedSvgBodyRawLen, sharedBody)) {
            return false;
        }
    }

    if (needWp) {
        outWallpaperHtml = dataDir + L"\\wallpaper.html";
        if (!AssembleAndWriteAsset(
                outWallpaperHtml, sharedBody,
                kWpPrefixZ, kWpPrefixZ_len, kWpPrefixRawLen,
                kWpSuffixZ, kWpSuffixZ_len, kWpSuffixRawLen)) {
            return false;
        }
    } else {
        outWallpaperHtml = overrideWp;
    }

    if (needIdx) {
        outPreviewHtml = dataDir + L"\\interactive_preview.html";
        if (!AssembleAndWriteAsset(
                outPreviewHtml, sharedBody,
                kIdxPrefixZ, kIdxPrefixZ_len, kIdxPrefixRawLen,
                kIdxSuffixZ, kIdxSuffixZ_len, kIdxSuffixRawLen)) {
            return false;
        }
    } else {
        outPreviewHtml = overrideIdx;
    }
    return true;
}

std::wstring FilePathToUri(const std::wstring& path) {
    wchar_t uri[2048]{};
    DWORD uriLen = static_cast<DWORD>(std::size(uri));
    if (SUCCEEDED(UrlCreateFromPathW(path.c_str(), uri, &uriLen, 0))) {
        return std::wstring(uri);
    }
    std::wstring s = path;
    for (wchar_t& c : s) {
        if (c == L'\\') c = L'/';
    }
    return L"file:///" + s;
}

// ============================================================================
// Configuration & Autostart
// ============================================================================

struct WallpaperConfig {
    bool enabled = true;
    bool parallaxEnabled = true;
    bool microMotionEnabled = true;
    double parallaxStrength = 1.0;

    static bool ParseBoolField(const std::string& json, const char* key, bool& outVal) {
        std::string needle = std::string("\"") + key + "\"";
        size_t pos = json.find(needle);
        if (pos == std::string::npos) return false;
        pos = json.find(':', pos + needle.size());
        if (pos == std::string::npos) return false;
        ++pos;
        while (pos < json.size() && (json[pos] == ' ' || json[pos] == '\t' || json[pos] == '\r' || json[pos] == '\n')) ++pos;
        if (json.compare(pos, 4, "true") == 0) {
            outVal = true;
            return true;
        }
        if (json.compare(pos, 5, "false") == 0) {
            outVal = false;
            return true;
        }
        return false;
    }

    static bool ParseDoubleField(const std::string& json, const char* key, double& outVal) {
        std::string needle = std::string("\"") + key + "\"";
        size_t pos = json.find(needle);
        if (pos == std::string::npos) return false;
        pos = json.find(':', pos + needle.size());
        if (pos == std::string::npos) return false;
        ++pos;
        char* endPtr = nullptr;
        double v = std::strtod(json.c_str() + pos, &endPtr);
        if (endPtr == json.c_str() + pos || !std::isfinite(v)) return false;
        outVal = v;
        return true;
    }

    static WallpaperConfig Load(const std::wstring& configPath) {
        WallpaperConfig cfg;
        std::vector<uint8_t> bytes;
        if (!ReadFileBytes(configPath, bytes) || bytes.empty()) return cfg;
        std::string json(bytes.begin(), bytes.end());
        ParseBoolField(json, "Enabled", cfg.enabled);
        ParseBoolField(json, "ParallaxEnabled", cfg.parallaxEnabled);
        ParseBoolField(json, "MicroMotionEnabled", cfg.microMotionEnabled);
        if (ParseDoubleField(json, "ParallaxStrength", cfg.parallaxStrength)) {
            cfg.parallaxStrength = std::clamp(cfg.parallaxStrength, 0.2, 1.8);
        }
        return cfg;
    }

    void Save(const std::wstring& configPath) const {
        char buf[512]{};
        std::snprintf(
            buf, sizeof(buf),
            "{\r\n"
            "  \"Enabled\": %s,\r\n"
            "  \"ParallaxEnabled\": %s,\r\n"
            "  \"MicroMotionEnabled\": %s,\r\n"
            "  \"ParallaxStrength\": %.2f\r\n"
            "}\r\n",
            enabled ? "true" : "false",
            parallaxEnabled ? "true" : "false",
            microMotionEnabled ? "true" : "false",
            parallaxStrength);
        WriteFileBytes(configPath, reinterpret_cast<const uint8_t*>(buf), std::strlen(buf));
    }

    static bool IsAutoStartEnabled() {
        HKEY hKey = nullptr;
        if (RegOpenKeyExW(HKEY_CURRENT_USER, kRunRegPath, 0, KEY_READ, &hKey) != ERROR_SUCCESS) {
            return false;
        }
        DWORD type = 0;
        DWORD size = 0;
        LSTATUS st = RegQueryValueExW(hKey, kRunValueName, nullptr, &type, nullptr, &size);
        RegCloseKey(hKey);
        return st == ERROR_SUCCESS && (type == REG_SZ || type == REG_EXPAND_SZ) && size > sizeof(wchar_t);
    }

    static bool SetAutoStart(bool enable, const std::wstring& exePath) {
        HKEY hKey = nullptr;
        if (RegCreateKeyExW(HKEY_CURRENT_USER, kRunRegPath, 0, nullptr, 0, KEY_WRITE, nullptr, &hKey, nullptr) != ERROR_SUCCESS) {
            return false;
        }
        LSTATUS st = ERROR_SUCCESS;
        if (enable) {
            std::wstring quoted = L"\"" + exePath + L"\"";
            DWORD byteLen = static_cast<DWORD>((quoted.size() + 1) * sizeof(wchar_t));
            st = RegSetValueExW(hKey, kRunValueName, 0, REG_SZ, reinterpret_cast<const BYTE*>(quoted.c_str()), byteLen);
        } else {
            st = RegDeleteValueW(hKey, kRunValueName);
            if (st == ERROR_FILE_NOT_FOUND) st = ERROR_SUCCESS;
        }
        RegCloseKey(hKey);
        return st == ERROR_SUCCESS;
    }
};

// ============================================================================
// Desktop Parenting (Windows 11 24H2/25H2 RaisedProgmanChild + Legacy WorkerW)
// ============================================================================

namespace NativeDesktop {

constexpr int kWsExNoRedirectionBitmap = 0x00200000;

enum class AttachMode {
    None,
    RaisedProgmanChild,
    LegacyWorkerW
};

struct AttachInfo {
    AttachMode mode = AttachMode::None;
    HWND parentHwnd = nullptr;
    HWND shellDefViewHwnd = nullptr;
    HWND systemWorkerHwnd = nullptr;
};

struct LegacySearch {
    HWND parentWorker = nullptr;
    HWND shellView = nullptr;
    HWND wallpaperWorker = nullptr;
};

BOOL CALLBACK EnumLegacyProc(HWND top, LPARAM lParam) {
    auto* res = reinterpret_cast<LegacySearch*>(lParam);
    HWND shell = FindWindowExW(top, nullptr, L"SHELLDLL_DefView", nullptr);
    if (shell != nullptr) {
        res->parentWorker = top;
        res->shellView = shell;
        res->wallpaperWorker = FindWindowExW(nullptr, top, L"WorkerW", nullptr);
        return FALSE;
    }
    return TRUE;
}

HWND FindLegacyWorkerW(HWND& outShellParent, HWND& outShellView) {
    LegacySearch res{};
    EnumWindows(EnumLegacyProc, reinterpret_cast<LPARAM>(&res));
    outShellParent = res.parentWorker;
    outShellView = res.shellView;
    return res.wallpaperWorker;
}

AttachInfo AttachToDesktop(HWND hwnd, const RECT& primaryBounds) {
    HWND progman = FindWindowW(L"Progman", L"Program Manager");
    if (!progman) progman = FindWindowW(L"Progman", nullptr);
    if (!progman) return {};

    DWORD_PTR msgRes = 0;
    SendMessageTimeoutW(progman, 0x052C, 0x0D, 0x01, SMTO_NORMAL, 1000, &msgRes);

    HWND progShellView = FindWindowExW(progman, nullptr, L"SHELLDLL_DefView", nullptr);
    HWND progWorker = FindWindowExW(progman, nullptr, L"WorkerW", nullptr);
    LONG_PTR progExStyle = GetWindowLongPtrW(progman, GWL_EXSTYLE);
    bool isRaisedDesktop = (progExStyle & kWsExNoRedirectionBitmap) != 0;

    HWND legacyShellParent = nullptr;
    HWND legacyShellView = nullptr;
    HWND legacyWorker = FindLegacyWorkerW(legacyShellParent, legacyShellView);
    if (!progWorker && !legacyWorker) {
        SendMessageTimeoutW(progman, 0x052C, 0, 0, SMTO_NORMAL, 1000, &msgRes);
        progShellView = FindWindowExW(progman, nullptr, L"SHELLDLL_DefView", nullptr);
        progWorker = FindWindowExW(progman, nullptr, L"WorkerW", nullptr);
        legacyWorker = FindLegacyWorkerW(legacyShellParent, legacyShellView);
    }

    LONG_PTR ex = GetWindowLongPtrW(hwnd, GWL_EXSTYLE);
    ex |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE;
    SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex);
    SetLayeredWindowAttributes(hwnd, 0, 255, LWA_ALPHA);

    const int width = primaryBounds.right - primaryBounds.left;
    const int height = primaryBounds.bottom - primaryBounds.top;

    if (progShellView && (isRaisedDesktop || progWorker)) {
        if (GetParent(hwnd) != progman) {
            SetParent(hwnd, progman);
        }
        LONG_PTR st = GetWindowLongPtrW(hwnd, GWL_STYLE);
        st = (st & ~static_cast<LONG_PTR>(WS_POPUP)) | WS_CHILD | WS_CLIPSIBLINGS | WS_CLIPCHILDREN;
        SetWindowLongPtrW(hwnd, GWL_STYLE, st);

        POINT pt{primaryBounds.left, primaryBounds.top};
        MapWindowPoints(nullptr, progman, &pt, 1);

        SetWindowPos(
            hwnd, progShellView, pt.x, pt.y, width, height,
            SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_FRAMECHANGED);

        return AttachInfo{AttachMode::RaisedProgmanChild, progman, progShellView, progWorker};
    }

    if (legacyWorker) {
        if (GetParent(hwnd) != legacyWorker) {
            SetParent(hwnd, legacyWorker);
        }
        LONG_PTR st = GetWindowLongPtrW(hwnd, GWL_STYLE);
        st = (st & ~static_cast<LONG_PTR>(WS_POPUP)) | WS_CHILD | WS_CLIPSIBLINGS | WS_CLIPCHILDREN;
        SetWindowLongPtrW(hwnd, GWL_STYLE, st);

        POINT pt{primaryBounds.left, primaryBounds.top};
        MapWindowPoints(nullptr, legacyWorker, &pt, 1);

        SetWindowPos(
            hwnd, HWND_TOP, pt.x, pt.y, width, height,
            SWP_NOACTIVATE | SWP_SHOWWINDOW | SWP_FRAMECHANGED);

        return AttachInfo{AttachMode::LegacyWorkerW, legacyWorker, legacyShellView, legacyWorker};
    }

    return {};
}

void DetachFromDesktop(HWND hwnd) {
    if (!hwnd || !IsWindow(hwnd)) return;
    ShowWindow(hwnd, SW_HIDE);
    if (GetParent(hwnd) != nullptr) {
        SetParent(hwnd, nullptr);
        LONG_PTR st = GetWindowLongPtrW(hwnd, GWL_STYLE);
        st = (st & ~static_cast<LONG_PTR>(WS_CHILD)) | static_cast<LONG_PTR>(WS_POPUP);
        SetWindowLongPtrW(hwnd, GWL_STYLE, st);
        SetWindowPos(hwnd, nullptr, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_HIDEWINDOW | SWP_FRAMECHANGED);
    }
}

bool IsAttachmentHealthy(HWND hwnd, const AttachInfo& info) {
    if (!hwnd || !IsWindow(hwnd) || info.mode == AttachMode::None) return false;
    if (!IsWindow(info.parentHwnd) || GetParent(hwnd) != info.parentHwnd) return false;
    if (!IsWindowVisible(hwnd)) return false;

    if (info.mode == AttachMode::RaisedProgmanChild && IsWindow(info.shellDefViewHwnd)) {
        bool seenShell = false;
        bool seenSelfAfterShell = false;
        HWND cur = GetWindow(info.parentHwnd, GW_HWNDFIRST);
        int guard = 0;
        while (cur && guard++ < 64) {
            if (cur == info.shellDefViewHwnd) {
                seenShell = true;
            } else if (cur == hwnd) {
                if (!seenShell) return false;
                seenSelfAfterShell = true;
            } else if (info.systemWorkerHwnd && cur == info.systemWorkerHwnd) {
                return seenSelfAfterShell;
            }
            cur = GetWindow(cur, GW_HWNDNEXT);
        }
        return seenSelfAfterShell;
    }
    return true;
}

} // namespace NativeDesktop

// ============================================================================
// Application State & Window Logic
// ============================================================================

struct AppState {
    HINSTANCE hInstance = nullptr;
    HICON trayIcon = nullptr;
    HICON appIcon = nullptr;

    std::wstring exePath;
    std::wstring dataDir;
    std::wstring configPath;
    std::wstring ipcCmdPath;
    std::wstring wallpaperHtmlPath;
    std::wstring previewHtmlPath;
    WallpaperConfig config;

    HWND trayHwnd = nullptr;
    HWND wallpaperHwnd = nullptr;
    UINT taskbarCreatedMsg = 0;

    NativeDesktop::AttachInfo attachInfo{};
    bool sessionLocked = false;
    bool webViewReady = false;
    bool webViewInitStarted = false;
    double lastSentNx = -1.0;
    double lastSentNy = -1.0;

    ComPtr<ICoreWebView2Environment> webViewEnv;
    ComPtr<ICoreWebView2Controller> webViewController;
    ComPtr<ICoreWebView2> webView;

    HANDLE ipcEvent = nullptr;
    HANDLE stopEvent = nullptr;
    std::thread ipcThread;
    bool shuttingDown = false;
};

AppState g_app;

RECT GetPrimaryScreenBounds() {
    POINT origin{0, 0};
    HMONITOR mon = MonitorFromPoint(origin, MONITOR_DEFAULTTOPRIMARY);
    MONITORINFO mi{};
    mi.cbSize = sizeof(mi);
    if (mon && GetMonitorInfoW(mon, &mi)) {
        return mi.rcMonitor;
    }
    return RECT{0, 0, GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN)};
}

void UpdateTrayTooltip() {
    if (!g_app.trayHwnd) return;
    NOTIFYICONDATAW nid{};
    nid.cbSize = sizeof(nid);
    nid.hWnd = g_app.trayHwnd;
    nid.uID = 1;
    nid.uFlags = NIF_TIP;
    const wchar_t* tip = g_app.config.enabled
        ? L"Edgerunners 动态壁纸 (已开启)"
        : L"Edgerunners 动态壁纸 (已关闭)";
    wcsncpy_s(nid.szTip, tip, _TRUNCATE);
    Shell_NotifyIconW(NIM_MODIFY, &nid);
}

void ShowTrayBalloon(const wchar_t* title, const wchar_t* body) {
    if (!g_app.trayHwnd) return;
    NOTIFYICONDATAW nid{};
    nid.cbSize = sizeof(nid);
    nid.hWnd = g_app.trayHwnd;
    nid.uID = 1;
    nid.uFlags = NIF_INFO;
    nid.dwInfoFlags = NIIF_INFO;
    wcsncpy_s(nid.szInfoTitle, title, _TRUNCATE);
    wcsncpy_s(nid.szInfo, body, _TRUNCATE);
    Shell_NotifyIconW(NIM_MODIFY, &nid);
}

void AddTrayIcon() {
    if (!g_app.trayHwnd) return;
    NOTIFYICONDATAW nid{};
    nid.cbSize = sizeof(nid);
    nid.hWnd = g_app.trayHwnd;
    nid.uID = 1;
    nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP;
    nid.uCallbackMessage = WM_TRAYICON;
    nid.hIcon = g_app.trayIcon;
    const wchar_t* tip = g_app.config.enabled
        ? L"Edgerunners 动态壁纸 (已开启)"
        : L"Edgerunners 动态壁纸 (已关闭)";
    wcsncpy_s(nid.szTip, tip, _TRUNCATE);
    Shell_NotifyIconW(NIM_ADD, &nid);
}

void RemoveTrayIcon() {
    if (!g_app.trayHwnd) return;
    NOTIFYICONDATAW nid{};
    nid.cbSize = sizeof(nid);
    nid.hWnd = g_app.trayHwnd;
    nid.uID = 1;
    Shell_NotifyIconW(NIM_DELETE, &nid);
}

void PushConfigToWebView() {
    if (!g_app.webViewReady || !g_app.webView) return;
    char json[256]{};
    std::snprintf(
        json, sizeof(json),
        "{\"type\":\"config\",\"active\":%s,\"parallax\":%s,\"microMotion\":%s,\"strength\":%.2f}",
        (g_app.config.enabled && !g_app.sessionLocked) ? "true" : "false",
        g_app.config.parallaxEnabled ? "true" : "false",
        g_app.config.microMotionEnabled ? "true" : "false",
        g_app.config.parallaxStrength);
    std::wstring wjson = Utf8ToWide(json);
    g_app.webView->PostWebMessageAsJson(wjson.c_str());
}

void ResizeWebViewToPrimary() {
    if (!g_app.webViewController) return;
    RECT primary = GetPrimaryScreenBounds();
    RECT bounds{0, 0, primary.right - primary.left, primary.bottom - primary.top};
    g_app.webViewController->put_Bounds(bounds);
}

void ApplyEnabledState() {
    if (g_app.config.enabled && !g_app.sessionLocked) {
        if (g_app.wallpaperHwnd) {
            RECT primary = GetPrimaryScreenBounds();
            g_app.attachInfo = NativeDesktop::AttachToDesktop(g_app.wallpaperHwnd, primary);
            ResizeWebViewToPrimary();
            if (g_app.webViewController) g_app.webViewController->put_IsVisible(TRUE);
            SetTimer(g_app.wallpaperHwnd, TIMER_CURSOR, 16, nullptr);
        }
    } else {
        if (g_app.wallpaperHwnd) {
            KillTimer(g_app.wallpaperHwnd, TIMER_CURSOR);
            if (g_app.webViewController) g_app.webViewController->put_IsVisible(FALSE);
            NativeDesktop::DetachFromDesktop(g_app.wallpaperHwnd);
            g_app.attachInfo = {};
        }
    }
    PushConfigToWebView();
    UpdateTrayTooltip();
}

void SaveAndApplyConfig() {
    g_app.config.Save(g_app.configPath);
    ApplyEnabledState();
}

void ToggleEnabled() {
    g_app.config.enabled = !g_app.config.enabled;
    SaveAndApplyConfig();
}

void ApplyCliCommand(const std::wstring& cmd, bool saveConfig) {
    bool changed = false;
    if (cmd == L"--on" && !g_app.config.enabled) {
        g_app.config.enabled = true;
        changed = true;
    } else if (cmd == L"--off" && g_app.config.enabled) {
        g_app.config.enabled = false;
        changed = true;
    } else if (cmd == L"--toggle") {
        g_app.config.enabled = !g_app.config.enabled;
        changed = true;
    }

    if (changed) {
        if (saveConfig) {
            SaveAndApplyConfig();
        } else {
            ApplyEnabledState();
        }
    } else {
        UpdateTrayTooltip();
    }
}

void HandleRemoteIpcCommand() {
    std::wstring cmd = L"activate";
    std::vector<uint8_t> bytes;
    if (ReadFileBytes(g_app.ipcCmdPath, bytes) && !bytes.empty()) {
        std::string s(bytes.begin(), bytes.end());
        cmd = Utf8ToWide(TrimLowerAscii(s));
    }
    if (cmd == L"--toggle" || cmd == L"--on" || cmd == L"--off") {
        ApplyCliCommand(cmd, true);
        ShowTrayBalloon(
            L"Edgerunners 动态壁纸",
            g_app.config.enabled ? L"动态壁纸已开启。" : L"动态壁纸已关闭（已恢复系统静态壁纸）。");
    } else {
        if (!g_app.config.enabled) {
            g_app.config.enabled = true;
            SaveAndApplyConfig();
        } else {
            RECT primary = GetPrimaryScreenBounds();
            g_app.attachInfo = NativeDesktop::AttachToDesktop(g_app.wallpaperHwnd, primary);
            ResizeWebViewToPrimary();
        }
        ShowTrayBalloon(
            L"Edgerunners 动态壁纸",
            L"动态壁纸已在后台运行，可在右下角托盘图标右键开关。");
    }
}

void InitializeWebView2() {
    if (g_app.webViewInitStarted || !g_app.wallpaperHwnd) return;
    g_app.webViewInitStarted = true;

    std::wstring udf = g_app.dataDir + L"\\WebView2Data";
    CreateDirectoryW(udf.c_str(), nullptr);

    HRESULT hr = CreateCoreWebView2EnvironmentWithOptions(
        nullptr,
        udf.c_str(),
        nullptr,
        Callback<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler>(
            [](HRESULT envResult, ICoreWebView2Environment* env) -> HRESULT {
                if (FAILED(envResult) || !env || g_app.shuttingDown) return S_OK;
                g_app.webViewEnv = env;

                env->CreateCoreWebView2Controller(
                    g_app.wallpaperHwnd,
                    Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>(
                        [](HRESULT ctrlResult, ICoreWebView2Controller* controller) -> HRESULT {
                            if (FAILED(ctrlResult) || !controller || g_app.shuttingDown) return S_OK;
                            g_app.webViewController = controller;
                            controller->get_CoreWebView2(&g_app.webView);

                            ComPtr<ICoreWebView2Controller2> ctrl2;
                            if (SUCCEEDED(controller->QueryInterface(IID_PPV_ARGS(&ctrl2))) && ctrl2) {
                                COREWEBVIEW2_COLOR bg{255, 1, 20, 66};
                                ctrl2->put_DefaultBackgroundColor(bg);
                            }

                            if (g_app.webView) {
                                ComPtr<ICoreWebView2Settings> settings;
                                if (SUCCEEDED(g_app.webView->get_Settings(&settings)) && settings) {
                                    settings->put_AreDefaultContextMenusEnabled(FALSE);
                                    settings->put_IsStatusBarEnabled(FALSE);
                                    settings->put_IsZoomControlEnabled(FALSE);
                                    settings->put_AreDevToolsEnabled(FALSE);
                                }

                                EventRegistrationToken navToken{};
                                g_app.webView->add_NavigationCompleted(
                                    Callback<ICoreWebView2NavigationCompletedEventHandler>(
                                        [](ICoreWebView2*, ICoreWebView2NavigationCompletedEventArgs* args) -> HRESULT {
                                            BOOL ok = FALSE;
                                            if (args && SUCCEEDED(args->get_IsSuccess(&ok)) && ok) {
                                                g_app.webViewReady = true;
                                                PushConfigToWebView();
                                            }
                                            return S_OK;
                                        }).Get(),
                                    &navToken);

                                std::wstring uri = FilePathToUri(g_app.wallpaperHtmlPath);
                                g_app.webView->Navigate(uri.c_str());
                            }

                            ResizeWebViewToPrimary();
                            ApplyEnabledState();
                            return S_OK;
                        }).Get());
                return S_OK;
            }).Get());

    if (FAILED(hr)) {
        ShowTrayBalloon(
            L"WebView2 初始化失败",
            L"未检测到 Microsoft Edge WebView2 Runtime，请安装后重试。");
    }
}

void ShowContextMenu() {
    HMENU root = CreatePopupMenu();
    HMENU strengthMenu = CreatePopupMenu();
    if (!root || !strengthMenu) {
        if (root) DestroyMenu(root);
        if (strengthMenu) DestroyMenu(strengthMenu);
        return;
    }

    AppendMenuW(root, MF_STRING, IDM_TOGGLE_ENABLED,
        g_app.config.enabled ? L"● 动态壁纸：已开启（点击关闭）" : L"○ 动态壁纸：已关闭（点击开启）");
    AppendMenuW(root, MF_SEPARATOR, 0, nullptr);

    AppendMenuW(root, MF_STRING | (g_app.config.parallaxEnabled ? MF_CHECKED : MF_UNCHECKED),
        IDM_TOGGLE_PARALLAX, L"鼠标实时景深 (免聚焦追踪)");
    AppendMenuW(root, MF_STRING | (g_app.config.microMotionEnabled ? MF_CHECKED : MF_UNCHECKED),
        IDM_TOGGLE_MICRO, L"烟雾与发丝微动");

    bool isLow = std::abs(g_app.config.parallaxStrength - 0.6) < 0.08;
    bool isStd = std::abs(g_app.config.parallaxStrength - 1.0) < 0.08;
    bool isHigh = std::abs(g_app.config.parallaxStrength - 1.4) < 0.08;
    AppendMenuW(strengthMenu, MF_STRING | (isLow ? MF_CHECKED : MF_UNCHECKED), IDM_STRENGTH_LOW, L"柔和 (0.6x)");
    AppendMenuW(strengthMenu, MF_STRING | (isStd ? MF_CHECKED : MF_UNCHECKED), IDM_STRENGTH_STD, L"标准 (1.0x)");
    AppendMenuW(strengthMenu, MF_STRING | (isHigh ? MF_CHECKED : MF_UNCHECKED), IDM_STRENGTH_HIGH, L"增强 (1.4x)");
    AppendMenuW(root, MF_POPUP, reinterpret_cast<UINT_PTR>(strengthMenu), L"景深强度");

    AppendMenuW(root, MF_SEPARATOR, 0, nullptr);
    AppendMenuW(root, MF_STRING | (WallpaperConfig::IsAutoStartEnabled() ? MF_CHECKED : MF_UNCHECKED),
        IDM_AUTOSTART, L"开机自启动");
    AppendMenuW(root, MF_STRING, IDM_REATTACH, L"重新附着桌面层级 (刷新)");
    AppendMenuW(root, MF_SEPARATOR, 0, nullptr);
    AppendMenuW(root, MF_STRING, IDM_OPEN_BROWSER, L"在浏览器中打开互动版");
    AppendMenuW(root, MF_STRING, IDM_EXIT, L"退出动态壁纸");

    POINT pt{};
    GetCursorPos(&pt);
    SetForegroundWindow(g_app.trayHwnd);
    TrackPopupMenu(root, TPM_RIGHTBUTTON | TPM_LEFTALIGN | TPM_BOTTOMALIGN, pt.x, pt.y, 0, g_app.trayHwnd, nullptr);
    PostMessageW(g_app.trayHwnd, WM_NULL, 0, 0);
    DestroyMenu(root);
}

void HandleMenuCommand(UINT id) {
    switch (id) {
    case IDM_TOGGLE_ENABLED:
        ToggleEnabled();
        break;
    case IDM_TOGGLE_PARALLAX:
        g_app.config.parallaxEnabled = !g_app.config.parallaxEnabled;
        SaveAndApplyConfig();
        break;
    case IDM_TOGGLE_MICRO:
        g_app.config.microMotionEnabled = !g_app.config.microMotionEnabled;
        SaveAndApplyConfig();
        break;
    case IDM_STRENGTH_LOW:
        g_app.config.parallaxStrength = 0.6;
        SaveAndApplyConfig();
        break;
    case IDM_STRENGTH_STD:
        g_app.config.parallaxStrength = 1.0;
        SaveAndApplyConfig();
        break;
    case IDM_STRENGTH_HIGH:
        g_app.config.parallaxStrength = 1.4;
        SaveAndApplyConfig();
        break;
    case IDM_AUTOSTART: {
        bool next = !WallpaperConfig::IsAutoStartEnabled();
        WallpaperConfig::SetAutoStart(next, g_app.exePath);
        break;
    }
    case IDM_REATTACH:
        if (!g_app.config.enabled) {
            g_app.config.enabled = true;
            SaveAndApplyConfig();
        } else {
            RECT primary = GetPrimaryScreenBounds();
            g_app.attachInfo = NativeDesktop::AttachToDesktop(g_app.wallpaperHwnd, primary);
            ResizeWebViewToPrimary();
        }
        break;
    case IDM_OPEN_BROWSER:
        ShellExecuteW(nullptr, L"open", g_app.previewHtmlPath.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
        break;
    case IDM_EXIT:
        g_app.shuttingDown = true;
        if (g_app.stopEvent) SetEvent(g_app.stopEvent);
        if (g_app.wallpaperHwnd) DestroyWindow(g_app.wallpaperHwnd);
        DestroyWindow(g_app.trayHwnd);
        break;
    }
}

LRESULT CALLBACK WallpaperWndProc(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam) {
    switch (msg) {
    case WM_TIMER:
        if (wParam == TIMER_CURSOR) {
            if (!g_app.config.enabled || !g_app.config.parallaxEnabled || !g_app.webViewReady || !g_app.webView || g_app.sessionLocked) {
                return 0;
            }
            POINT pt{};
            if (!GetCursorPos(&pt)) return 0;
            RECT bounds = GetPrimaryScreenBounds();
            int w = bounds.right - bounds.left;
            int h = bounds.bottom - bounds.top;
            if (w <= 0 || h <= 0) return 0;

            double nx = std::clamp((pt.x - bounds.left) / static_cast<double>(w), 0.0, 1.0);
            double ny = std::clamp((pt.y - bounds.top) / static_cast<double>(h), 0.0, 1.0);
            if (std::abs(nx - g_app.lastSentNx) < 0.0008 && std::abs(ny - g_app.lastSentNy) < 0.0008) {
                return 0;
            }
            g_app.lastSentNx = nx;
            g_app.lastSentNy = ny;

            char json[128]{};
            std::snprintf(json, sizeof(json), "{\"type\":\"cursor\",\"nx\":%.4f,\"ny\":%.4f}", nx, ny);
            std::wstring wjson = Utf8ToWide(json);
            g_app.webView->PostWebMessageAsJson(wjson.c_str());
            return 0;
        } else if (wParam == TIMER_WATCHDOG) {
            if (!g_app.config.enabled || g_app.sessionLocked) return 0;
            if (!NativeDesktop::IsAttachmentHealthy(hwnd, g_app.attachInfo)) {
                RECT primary = GetPrimaryScreenBounds();
                g_app.attachInfo = NativeDesktop::AttachToDesktop(hwnd, primary);
                ResizeWebViewToPrimary();
            }
            return 0;
        }
        break;

    case WM_DESTROY:
        KillTimer(hwnd, TIMER_CURSOR);
        KillTimer(hwnd, TIMER_WATCHDOG);
        NativeDesktop::DetachFromDesktop(hwnd);
        if (g_app.webViewController) {
            g_app.webViewController->Close();
            g_app.webViewController.Reset();
        }
        g_app.webView.Reset();
        g_app.webViewEnv.Reset();
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wParam, lParam);
}

LRESULT CALLBACK TrayWndProc(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam) {
    if (g_app.taskbarCreatedMsg != 0 && msg == g_app.taskbarCreatedMsg) {
        AddTrayIcon();
        if (g_app.config.enabled && !g_app.sessionLocked && g_app.wallpaperHwnd) {
            RECT primary = GetPrimaryScreenBounds();
            g_app.attachInfo = NativeDesktop::AttachToDesktop(g_app.wallpaperHwnd, primary);
            ResizeWebViewToPrimary();
        }
        return 0;
    }

    switch (msg) {
    case WM_TRAYICON:
        switch (LOWORD(lParam)) {
        case WM_LBUTTONDBLCLK:
            ToggleEnabled();
            break;
        case WM_RBUTTONUP:
        case WM_CONTEXTMENU:
            ShowContextMenu();
            break;
        }
        return 0;

    case WM_COMMAND:
        HandleMenuCommand(LOWORD(wParam));
        return 0;

    case WM_IPC_COMMAND:
        HandleRemoteIpcCommand();
        return 0;

    case WM_DISPLAYCHANGE:
        if (g_app.config.enabled && !g_app.sessionLocked && g_app.wallpaperHwnd) {
            RECT primary = GetPrimaryScreenBounds();
            g_app.attachInfo = NativeDesktop::AttachToDesktop(g_app.wallpaperHwnd, primary);
            ResizeWebViewToPrimary();
        }
        return 0;

    case WM_WTSSESSION_CHANGE:
        if (wParam == WTS_SESSION_LOCK) {
            g_app.sessionLocked = true;
            ApplyEnabledState();
        } else if (wParam == WTS_SESSION_UNLOCK) {
            g_app.sessionLocked = false;
            ApplyEnabledState();
        }
        return 0;

    case WM_DESTROY:
        WTSUnRegisterSessionNotification(hwnd);
        RemoveTrayIcon();
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wParam, lParam);
}

} // namespace

int WINAPI wWinMain(HINSTANCE hInstance, HINSTANCE, PWSTR, int) {
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);

    std::wstring cmd;
    int argc = 0;
    if (LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &argc)) {
        if (argc > 1 && argv[1]) cmd = TrimLower(argv[1]);
        LocalFree(argv);
    }

    std::wstring dataDir = GetLocalDataDir();
    std::wstring ipcCmdPath = dataDir + L"\\ipc.cmd";

    HANDLE hMutex = CreateMutexW(nullptr, TRUE, kMutexName);
    if (!hMutex || GetLastError() == ERROR_ALREADY_EXISTS) {
        std::string payload = cmd.empty() ? std::string("activate") : WideToUtf8(cmd);
        WriteFileBytes(ipcCmdPath, reinterpret_cast<const uint8_t*>(payload.data()), payload.size());
        if (HANDLE sig = OpenEventW(EVENT_MODIFY_STATE, FALSE, kSignalName)) {
            SetEvent(sig);
            CloseHandle(sig);
        }
        if (hMutex) CloseHandle(hMutex);
        return 0;
    }

    if (FAILED(CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED))) {
        CloseHandle(hMutex);
        return 1;
    }

    g_app.hInstance = hInstance;
    g_app.exePath = GetExePath();
    g_app.dataDir = dataDir;
    g_app.configPath = dataDir + L"\\config.json";
    g_app.ipcCmdPath = ipcCmdPath;
    g_app.config = WallpaperConfig::Load(g_app.configPath);
    ApplyCliCommand(cmd, true);

    std::wstring exeDir = GetDirName(g_app.exePath);
    if (!PrepareHtmlAssets(exeDir, g_app.dataDir, g_app.wallpaperHtmlPath, g_app.previewHtmlPath)) {
        CoUninitialize();
        CloseHandle(hMutex);
        return 1;
    }

    g_app.appIcon = static_cast<HICON>(LoadImageW(
        hInstance, MAKEINTRESOURCEW(IDI_APP_ICON), IMAGE_ICON, 0, 0, LR_DEFAULTSIZE | LR_DEFAULTCOLOR));
    g_app.trayIcon = static_cast<HICON>(LoadImageW(
        hInstance, MAKEINTRESOURCEW(IDI_APP_ICON), IMAGE_ICON,
        GetSystemMetrics(SM_CXSMICON), GetSystemMetrics(SM_CYSMICON), LR_DEFAULTCOLOR));
    if (!g_app.trayIcon) g_app.trayIcon = g_app.appIcon;

    g_app.taskbarCreatedMsg = RegisterWindowMessageW(L"TaskbarCreated");

    WNDCLASSEXW trayWc{};
    trayWc.cbSize = sizeof(trayWc);
    trayWc.lpfnWndProc = TrayWndProc;
    trayWc.hInstance = hInstance;
    trayWc.hIcon = g_app.appIcon;
    trayWc.hIconSm = g_app.trayIcon;
    trayWc.lpszClassName = L"EdgerunnersTrayHost";
    RegisterClassExW(&trayWc);

    WNDCLASSEXW wpWc{};
    wpWc.cbSize = sizeof(wpWc);
    wpWc.lpfnWndProc = WallpaperWndProc;
    wpWc.hInstance = hInstance;
    wpWc.hIcon = g_app.appIcon;
    wpWc.hbrBackground = CreateSolidBrush(RGB(1, 20, 66));
    wpWc.lpszClassName = L"EdgerunnersWallpaperHost";
    RegisterClassExW(&wpWc);

    g_app.trayHwnd = CreateWindowExW(
        WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
        trayWc.lpszClassName,
        L"EdgerunnersWallpaperTray",
        WS_POPUP,
        -32000, -32000, 1, 1,
        nullptr, nullptr, hInstance, nullptr);

    RECT primary = GetPrimaryScreenBounds();
    g_app.wallpaperHwnd = CreateWindowExW(
        WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_LAYERED,
        wpWc.lpszClassName,
        L"Edgerunners Live SVG Wallpaper",
        WS_POPUP,
        primary.left, primary.top,
        primary.right - primary.left, primary.bottom - primary.top,
        nullptr, nullptr, hInstance, nullptr);

    WTSRegisterSessionNotification(g_app.trayHwnd, NOTIFY_FOR_THIS_SESSION);
    AddTrayIcon();
    SetTimer(g_app.wallpaperHwnd, TIMER_WATCHDOG, 2000, nullptr);
    InitializeWebView2();

    g_app.ipcEvent = CreateEventW(nullptr, FALSE, FALSE, kSignalName);
    g_app.stopEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    g_app.ipcThread = std::thread([]() {
        HANDLE handles[2] = {g_app.ipcEvent, g_app.stopEvent};
        for (;;) {
            DWORD waitRes = WaitForMultipleObjects(2, handles, FALSE, INFINITE);
            if (waitRes == WAIT_OBJECT_0) {
                if (g_app.trayHwnd && !g_app.shuttingDown) {
                    PostMessageW(g_app.trayHwnd, WM_IPC_COMMAND, 0, 0);
                }
            } else {
                break;
            }
        }
    });

    MSG msg{};
    while (GetMessageW(&msg, nullptr, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }

    g_app.shuttingDown = true;
    if (g_app.stopEvent) SetEvent(g_app.stopEvent);
    if (g_app.ipcThread.joinable()) g_app.ipcThread.join();
    if (g_app.ipcEvent) CloseHandle(g_app.ipcEvent);
    if (g_app.stopEvent) CloseHandle(g_app.stopEvent);

    if (g_app.trayIcon && g_app.trayIcon != g_app.appIcon) DestroyIcon(g_app.trayIcon);
    if (g_app.appIcon) DestroyIcon(g_app.appIcon);

    CoUninitialize();
    CloseHandle(hMutex);
    return 0;
}
