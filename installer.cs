// 课堂观察助手 原生 Windows 安装程序（C# / .NET Framework 4.x WinForms）
// 不依赖 PyInstaller onefile，不需要系统 TEMP 目录即可解压/安装。
// 编译：见 build_setup_native.bat / README。
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("课堂观察助手 安装程序")]
[assembly: AssemblyProduct("课堂观察助手")]
[assembly: AssemblyDescription("本地课堂观察与提醒 - Windows 安装程序")]
#if CORE_ONLY
[assembly: AssemblyVersion("0.1.9.21")]
[assembly: AssemblyFileVersion("0.1.9.21")]
#else
[assembly: AssemblyVersion("0.1.9.20")]
[assembly: AssemblyFileVersion("0.1.9.20")]
#endif
// 说明：本安装程序不使用 TEMP 目录保存内嵌 payload；默认安装到 Program Files（UAC 管理员）。

namespace ClassroomObserverSetup
{
    internal static class Program
    {
        public const string AppName = "课堂观察助手";
#if CORE_ONLY
        // v0.1.9-rc1：双文件安装版，核心安装器自动安装同目录 Media-Pack 获得完整功能（含两个新彩蛋）。
        public const string AppVersion = "0.1.9-rc1";
        public const bool EnableMediaPack = true;
        public const bool FullEmbedded = false;
        public const string MediaPackName = "ClassroomObserver-Media-Pack-0.1.9-rc1.zip";
#else
        // v0.1.9-rc1：纯单文件完整安装版，媒体与两个新彩蛋都已内嵌，不需要媒体包。
        public const string AppVersion = "0.1.9-rc1";
        public const bool EnableMediaPack = false;
        public const bool FullEmbedded = true;
        public const string MediaPackName = "ClassroomObserver-Media-Pack-0.1.9-rc1.zip";
#endif
        public const string AppExe = "ClassroomObserver.exe";
        public const string RuleName = "ClassroomObserver";
        public const string PayloadResource = "payload.zip";
        public const string MediaPackPrefix = "ClassroomObserver-Media-Pack-";
        public static string MediaPackOverride = null;
        public static string LogPath = DefaultLogPath();

        [STAThread]
        private static int Main(string[] args)
        {
            bool silent = false, shortcuts = true, firewall = true, launch = true;
            string target = null;
            for (int i = 0; i < args.Length; i++)
            {
                string a = args[i];
                if (a == "--silent") silent = true;
                else if (a == "--no-shortcuts") shortcuts = false;
                else if (a == "--no-firewall") firewall = false;
                else if (a == "--no-launch") launch = false;
                else if (a == "--target" && i + 1 < args.Length) target = args[++i];
                else if (a == "--media-pack" && i + 1 < args.Length) MediaPackOverride = args[++i];
                else if (a == "--log" && i + 1 < args.Length) LogPath = args[++i];
                else if (a == "--version")
                {
                    WriteLog("VERSION " + AppVersion);
                    return 0;
                }
            }
            if (string.IsNullOrEmpty(target)) target = DefaultTarget();
            if (silent)
            {
                InstallResult res = DoInstall(target, shortcuts, firewall, launch, delegate(string m) { WriteLog(m); });
                return res.Ok ? 0 : 1;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupForm(target, shortcuts, firewall, launch));
            return 0;
        }

        public static string DefaultTarget()
        {
            string pf = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
            if (string.IsNullOrEmpty(pf)) pf = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86);
            if (string.IsNullOrEmpty(pf)) pf = @"C:\Program Files";
            return Path.Combine(pf, "ClassroomObserver");
        }

        public static bool IsAdmin()
        {
            try
            {
                WindowsIdentity id = WindowsIdentity.GetCurrent();
                WindowsPrincipal principal = new WindowsPrincipal(id);
                return principal.IsInRole(WindowsBuiltInRole.Administrator);
            }
            catch { return false; }
        }

        public static string DefaultLogPath()
        {
            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            if (string.IsNullOrEmpty(local)) local = Path.GetTempPath();
            return Path.Combine(local, "ClassroomObserver-install.log");
        }

        public static void WriteLog(string message)
        {
            try
            {
                string dir = Path.GetDirectoryName(LogPath);
                if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
                File.AppendAllText(LogPath, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss ") + message + Environment.NewLine, Encoding.UTF8);
            }
            catch { }
        }

        private static string Quote(string s) { return "'" + (s ?? "").Replace("'", "''") + "'"; }

        private static string CleanPs(string text)
        {
            if (text == null) return "";
            if (text.IndexOf("<Objs", StringComparison.Ordinal) >= 0)
            {
                text = System.Text.RegularExpressions.Regex.Replace(text, "<[^>]+>", " ");
                text = text.Replace("_x000D_", " ").Replace("_x000A_", " ");
            }
            text = System.Text.RegularExpressions.Regex.Replace(text, "\\s+", " ").Trim();
            return text.Length > 500 ? text.Substring(0, 500) : text;
        }

        public static string RunPowerShell(string script, int timeoutMs)
        {
            string b64 = Convert.ToBase64String(Encoding.Unicode.GetBytes(script));
            ProcessStartInfo psi = new ProcessStartInfo();
            psi.FileName = "powershell.exe";
            psi.Arguments = "-NoProfile -ExecutionPolicy Bypass -EncodedCommand " + b64;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            Process p = null;
            try
            {
                p = Process.Start(psi);
                string stdout = p.StandardOutput.ReadToEnd();
                string stderr = p.StandardError.ReadToEnd();
                if (!p.WaitForExit(timeoutMs))
                {
                    try { p.Kill(); } catch { }
                    return "TIMEOUT " + CleanPs(stdout + " " + stderr);
                }
                string all = CleanPs(stdout + " " + stderr);
                return (p.ExitCode == 0 ? "OK " : "ERR " + p.ExitCode + " ") + all;
            }
            catch (Exception ex)
            {
                return "ERR " + ex.GetType().Name + ": " + ex.Message;
            }
            finally
            {
                if (p != null) { try { p.Dispose(); } catch { } }
            }
        }

        public static bool AppRunning()
        {
            try
            {
                Process[] ps = Process.GetProcessesByName("ClassroomObserver");
                return ps != null && ps.Length > 0;
            }
            catch { return false; }
        }

        public static bool IsOk(string psResult) { return psResult != null && psResult.StartsWith("OK"); }

        public static bool CreateShortcuts(string target, string exe, Action<string> log)
        {
            return CreateShortcuts(target, exe, true, true, log);
        }

        public static bool CreateShortcuts(string target, string exe, bool desktop, bool programs, Action<string> log)
        {
            if (!desktop && !programs)
            {
                log("未选择创建快捷方式。");
                return true;
            }
            string script = @"
$ErrorActionPreference = 'Stop'
$ws = New-Object -ComObject WScript.Shell
$target = " + Quote(target) + @"
$exe = " + Quote(exe) + @"
$doDesktop = " + (desktop ? "$true" : "$false") + @"
$doPrograms = " + (programs ? "$true" : "$false") + @"
$desktop = $env:CO_DESKTOP_DIR
if (-not $desktop) { $desktop = [Environment]::GetFolderPath('CommonDesktopDirectory') }
if (-not $desktop) { $desktop = [Environment]::GetFolderPath('Desktop') }
$programs = $env:CO_PROGRAMS_DIR
if (-not $programs) { $programs = [Environment]::GetFolderPath('CommonPrograms') }
if (-not $programs) { $programs = [Environment]::GetFolderPath('Programs') }
if ($doDesktop -and $desktop) {
  $s = $ws.CreateShortcut((Join-Path $desktop '课堂观察助手.lnk'))
  $s.TargetPath = $exe
  $s.WorkingDirectory = $target
  $s.IconLocation = ""$exe,0""
  $s.Description = '课堂观察助手 - 本地课堂观察与提醒'
  $s.Save()
}
if ($doPrograms -and $programs) {
  $s2 = $ws.CreateShortcut((Join-Path $programs '课堂观察助手.lnk'))
  $s2.TargetPath = $exe
  $s2.WorkingDirectory = $target
  $s2.IconLocation = ""$exe,0""
  $s2.Description = '课堂观察助手 - 本地课堂观察与提醒'
  $s2.Save()
}
Write-Output 'shortcuts-ok'
";
            string r = RunPowerShell(script, 60000);
            bool ok = IsOk(r);
            log("创建快捷方式：" + (ok ? "完成" : "失败（" + r + "）"));
            return ok;
        }

        public static string FindMediaPack()
        {
            if (!EnableMediaPack) return null;
            try
            {
                if (!string.IsNullOrEmpty(MediaPackOverride) && File.Exists(MediaPackOverride))
                    return Path.GetFullPath(MediaPackOverride);
                string dir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
                if (!string.IsNullOrEmpty(dir))
                {
                    string exact = Path.Combine(dir, MediaPackName);
                    if (File.Exists(exact)) return exact;
                    string[] found = Directory.GetFiles(dir, MediaPackPrefix + "*.zip");
                    if (found.Length > 0) return found[0];
                }
                string cwd = Environment.CurrentDirectory;
                if (!string.IsNullOrEmpty(cwd))
                {
                    string exact2 = Path.Combine(cwd, MediaPackName);
                    if (File.Exists(exact2)) return exact2;
                }
            }
            catch { }
            return null;
        }

        [DllImport("shell32.dll")]
        private static extern void SHChangeNotify(int wEventId, int uFlags, IntPtr dwItem1, IntPtr dwItem2);

        public static void RefreshShellIcons()
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo("ie4uinit.exe", "-show");
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.WindowStyle = ProcessWindowStyle.Hidden;
                Process p = Process.Start(psi);
                if (p != null) p.WaitForExit(3000);
            }
            catch { }
            try { SHChangeNotify(0x08000000, 0, IntPtr.Zero, IntPtr.Zero); } catch { }
        }

        public static bool InstallFirewall(string exe, Action<string> log)
        {
            string inner = @"
$ErrorActionPreference = 'Stop'
Remove-NetFirewallRule -DisplayName " + Quote(RuleName) + @" -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName " + Quote(RuleName) + @" -Direction Inbound -Action Allow -Program " + Quote(exe) + @" -Profile Any -Enabled True | Out-Null
Write-Output 'firewall-ok'
";
            string innerB64 = Convert.ToBase64String(Encoding.Unicode.GetBytes(inner));
            string outer = "$ErrorActionPreference='Stop'; $p = Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand','" + innerB64 + "') -Verb RunAs -Wait -PassThru; exit $p.ExitCode";
            bool admin = IsAdmin();
            log(admin ? "正在添加 Windows 防火墙规则（管理员模式）…" : "正在请求管理员权限以放行 Windows 防火墙（会弹出 UAC）…");
            string r = admin ? RunPowerShell(inner, 120000) : RunPowerShell(outer, 180000);
            bool ok = IsOk(r);
            if (ok) log("防火墙规则已添加（允许 ClassroomObserver.exe 入站）。");
            else log("未添加防火墙规则（可能取消了 UAC）。之后可在主界面点击“放行端口（管理员）”，或手动放行。");
            return ok;
        }

        public static bool LaunchApp(string exe, string target, Action<string> log)
        {
            try
            {
                if (IsAdmin())
                {
                    // Launch through Explorer so the app runs at normal user integrity,
                    // not as an elevated process (data should belong to the teacher).
                    ProcessStartInfo ep = new ProcessStartInfo();
                    ep.FileName = "explorer.exe";
                    ep.Arguments = "\"" + exe + "\"";
                    ep.UseShellExecute = true;
                    Process.Start(ep);
                }
                else
                {
                    ProcessStartInfo psi = new ProcessStartInfo();
                    psi.FileName = exe;
                    psi.WorkingDirectory = target;
                    psi.UseShellExecute = true;
                    Process.Start(psi);
                }
                log("已启动课堂观察助手。");
                return true;
            }
            catch (Exception ex)
            {
                log("启动失败：" + ex.Message);
                return false;
            }
        }

        public sealed class InstallResult
        {
            public bool Ok;
            public string Target = "";
            public string Exe = "";
            public bool Shortcuts;
            public bool Firewall;
            public bool Launched;
            public string Error = "";
        }

        public static string ExtractPayload(string target, Action<string> log, Action<int, int> progress = null, Action<string> step = null)
        {
            if (step != null) step("正在复制文件…");
            Directory.CreateDirectory(target);
            string exe = Path.Combine(target, AppExe);
            if (AppRunning()) throw new Exception("课堂观察助手正在运行。请先退出（主界面“设置 → 退出课堂观察助手”或右键悬浮窗退出），再安装。");
            string internalDir = Path.Combine(target, "_internal");
            if (Directory.Exists(internalDir)) Directory.Delete(internalDir, true);
            if (File.Exists(exe)) File.Delete(exe);
            log("正在解压程序到 " + target + " …");
            string rootFull = Path.GetFullPath(target).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
            using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(PayloadResource))
            {
                if (stream == null) throw new Exception("安装数据不完整：找不到内嵌的 " + PayloadResource);
                using (ZipArchive zip = new ZipArchive(stream, ZipArchiveMode.Read))
                {
                    int total = 0;
                    foreach (ZipArchiveEntry entry in zip.Entries)
                    {
                        string name = entry.FullName.Replace('\\', '/');
                        if (name.EndsWith("/")) continue;
                        if (name.StartsWith("data/")) continue;
                        total++;
                    }
                    if (progress != null) progress(0, total);
                    int count = 0;
                    foreach (ZipArchiveEntry entry in zip.Entries)
                    {
                        string name = entry.FullName.Replace('\\', '/');
                        if (name.EndsWith("/")) continue;
                        if (name.StartsWith("data/")) continue;
                        string rel = name.Replace('/', Path.DirectorySeparatorChar);
                        string dest = Path.GetFullPath(Path.Combine(target, rel));
                        if (!dest.StartsWith(rootFull, StringComparison.OrdinalIgnoreCase))
                            throw new Exception("安装数据包含非法路径：" + name);
                        string dir = Path.GetDirectoryName(dest);
                        if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
                        entry.ExtractToFile(dest, true);
                        count++;
                        if (progress != null && (count % 20 == 0 || count == total)) progress(count, total);
                    }
                    log("已解压 " + count + " 个文件。");
                }
            }
            if (!File.Exists(exe)) throw new Exception("安装数据不完整：未找到 ClassroomObserver.exe");
            return exe;
        }

        public static void ExtractMediaPack(string target, string packPath, Action<string> log,
            Action<int, int> progress = null, Action<string> step = null)
        {
            if (string.IsNullOrEmpty(packPath) || !File.Exists(packPath))
                throw new FileNotFoundException("未找到媒体组件包", packPath ?? "");
            if (step != null) step("正在安装媒体组件…");
            Directory.CreateDirectory(target);
            string rootFull = Path.GetFullPath(target);
            if (!rootFull.EndsWith(Path.DirectorySeparatorChar.ToString())) rootFull += Path.DirectorySeparatorChar;
            using (FileStream fs = File.OpenRead(packPath))
            using (ZipArchive zip = new ZipArchive(fs, ZipArchiveMode.Read))
            {
                int total = 0;
                foreach (ZipArchiveEntry entry in zip.Entries)
                {
                    string name = entry.FullName.Replace('\\', '/');
                    if (!name.EndsWith("/")) total++;
                }
                if (progress != null) progress(0, total);
                int count = 0;
                foreach (ZipArchiveEntry entry in zip.Entries)
                {
                    string name = entry.FullName.Replace('\\', '/');
                    if (name.EndsWith("/")) continue;
                    if (name.StartsWith("data/")) continue;
                    string rel = name.Replace('/', Path.DirectorySeparatorChar);
                    string dest = Path.GetFullPath(Path.Combine(target, rel));
                    if (!dest.StartsWith(rootFull, StringComparison.OrdinalIgnoreCase))
                        throw new Exception("媒体组件包包含非法路径：" + name);
                    string dir = Path.GetDirectoryName(dest);
                    if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
                    entry.ExtractToFile(dest, true);
                    count++;
                    if (progress != null && (count % 8 == 0 || count == total)) progress(count, total);
                }
                log("已安装媒体组件：" + Path.GetFileName(packPath) + "（" + count + " 个文件）");
            }
        }

        public static InstallResult DoInstall(string target, bool shortcuts, bool firewall, bool launch, Action<string> log)
        {
            InstallResult res = new InstallResult();
            res.Target = target;
            try
            {
                string exe = ExtractPayload(target, log);
                res.Exe = exe;
                if (EnableMediaPack)
                {
                    string mediaPack = FindMediaPack();
                    if (mediaPack != null)
                    {
                        try { ExtractMediaPack(target, mediaPack, log); }
                        catch (Exception ex) { log("媒体组件安装失败：" + ex.Message + "（核心程序仍可用，音频/示例视频可能不可用）"); }
                    }
                    else
                    {
                        log("未找到媒体组件包 " + MediaPackName + "：仅安装核心程序（无音频检测/示例视频）。");
                    }
                }
                else if (FullEmbedded)
                {
                    log("单文件完整安装版：媒体组件（音频检测/示例视频）已内嵌，无需媒体包。");
                }
                else
                {
                    log("核心版安装：不安装媒体组件包（无音频检测/示例视频）。");
                }
                if (shortcuts) res.Shortcuts = CreateShortcuts(target, exe, log);
                if (firewall) res.Firewall = InstallFirewall(exe, log);
                if (shortcuts || firewall) RefreshShellIcons();
                if (launch) res.Launched = LaunchApp(exe, target, log);
                res.Ok = true;
            }
            catch (UnauthorizedAccessException ex)
            {
                res.Error = ex.Message + " 请确认以管理员身份运行安装程序（会弹 UAC），或点击“浏览”选择可写目录（例如 D:\\ClassroomObserver）。";
                log("安装失败：" + res.Error);
            }
            catch (Exception ex)
            {
                res.Error = ex.Message;
                log("安装失败：" + ex.Message);
            }
            WriteLog("RESULT ok=" + res.Ok + " target=" + res.Target + " shortcuts=" + res.Shortcuts + " firewall=" + res.Firewall + " launched=" + res.Launched + " error=" + res.Error);
            return res;
        }
    }

    public sealed class SetupForm : Form
    {
        private string _target;
        private string _exe = "";
        private int _page;
        private bool _installing;
        private bool _finishing;
        private bool _failed;
        private bool _mediaFound;
        private string _mediaError = "";
        private readonly Panel[] _pages = new Panel[4];
        private readonly TextBox _txtPath;
        private readonly ComboBox _cmbQuick;
        private readonly Label _dirError;
        private readonly Label _mediaStatus;
        private readonly Label _stepLabel;
        private readonly ProgressBar _progress;
        private readonly Label _status;
        private readonly CheckBox _cbDesktop;
        private readonly CheckBox _cbStartMenu;
        private readonly CheckBox _cbFirewall;
        private readonly Label _finishStatus;
        private readonly Button _btnNext;

        public SetupForm(string target, bool shortcuts, bool firewall, bool launch)
        {
            _target = target;
            Text = Program.AppName + " 安装程序 v" + Program.AppVersion;
            ClientSize = new Size(660, 520);
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.FromArgb(246, 248, 252);
            Font = new Font("Microsoft YaHei UI", 9F);
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

            Panel header = new Panel();
            header.BackColor = Color.FromArgb(29, 78, 216);
            header.Location = new Point(0, 0);
            header.Size = new Size(660, 72);
            Controls.Add(header);

            Label title = new Label();
            title.Text = Program.AppName + " 安装程序";
            title.Font = new Font("Microsoft YaHei UI", 17F, FontStyle.Bold);
            title.ForeColor = Color.White;
            title.BackColor = Color.Transparent;
            title.AutoSize = true;
            title.Location = new Point(24, 12);
            header.Controls.Add(title);

            Label subtitle = new Label();
            subtitle.Text = "v" + Program.AppVersion + " · 本地课堂观察与提醒 · 教室电脑本地运行";
            subtitle.Font = new Font("Microsoft YaHei UI", 9F);
            subtitle.ForeColor = Color.FromArgb(219, 234, 254);
            subtitle.BackColor = Color.Transparent;
            subtitle.AutoSize = true;
            subtitle.Location = new Point(24, 44);
            header.Controls.Add(subtitle);

            // ---- Page 1: welcome ----
            _pages[0] = MakePage();
            Label welcome = MakeLabel(_pages[0], "欢迎使用课堂观察助手 v" + Program.AppVersion + " 安装程序",
                new Font("Microsoft YaHei UI", 16F, FontStyle.Bold), Color.FromArgb(31, 45, 68),
                30, 58, 600, 86);
            welcome.TextAlign = ContentAlignment.MiddleLeft;
            Label welcomeSub = MakeLabel(_pages[0], "点击下一步以开始安装",
                new Font("Microsoft YaHei UI", 11F), Color.FromArgb(70, 88, 113),
                32, 164, 596, 32);
            string welcomeHintText = Program.FullEmbedded
                ? "本版本为单文件完整安装版：音频检测（FFmpeg）与示例视频已内嵌，不需要媒体组件包。\n安装程序会先复制程序文件，然后在完成页选择创建快捷方式、放行防火墙等选项；全部步骤在同一个窗口完成。"
                : "本版本为双文件安装版（v" + Program.AppVersion + "）：完整功能（音频检测 + 示例视频 + 视频解码）需要把 Media-Pack 媒体组件包与安装程序放在同一文件夹，安装时会自动识别并一起安装；缺少媒体包时仍可安装核心程序（音频降级为仅视觉）。\n安装程序会先复制核心程序文件，然后在完成页选择创建快捷方式、放行防火墙等选项；全部步骤在同一个窗口完成。";
            Label welcomeHint = MakeLabel(_pages[0], welcomeHintText,
                new Font("Microsoft YaHei UI", 8.5F), Color.FromArgb(107, 122, 144),
                32, 220, 596, 70);

            // ---- Page 2: install directory ----
            _pages[1] = MakePage();
            MakeLabel(_pages[1], "请选择安装目录", new Font("Microsoft YaHei UI", 16F, FontStyle.Bold),
                Color.FromArgb(31, 45, 68), 30, 28, 596, 40);
            MakeLabel(_pages[1], "默认安装到 Program Files（需要管理员权限）；也可以直接输入其他可写目录，或从下方选择磁盘。",
                new Font("Microsoft YaHei UI", 8.5F), Color.FromArgb(107, 122, 144), 32, 72, 596, 30);
            _txtPath = new TextBox();
            _txtPath.Text = target;
            _txtPath.BackColor = Color.White;
            _txtPath.Location = new Point(32, 104);
            _txtPath.Size = new Size(596, 28);
            _pages[1].Controls.Add(_txtPath);

            MakeLabel(_pages[1], "快速选择磁盘（选中后自动设为 <盘符>\\ClassroomObserver）",
                new Font("Microsoft YaHei UI", 8.5F), Color.FromArgb(107, 122, 144), 32, 146, 596, 22);
            _cmbQuick = new ComboBox();
            _cmbQuick.DropDownStyle = ComboBoxStyle.DropDownList;
            _cmbQuick.Location = new Point(32, 170);
            _cmbQuick.Size = new Size(240, 26);
            _pages[1].Controls.Add(_cmbQuick);
            try
            {
                _cmbQuick.Items.Add("默认目录");
                foreach (DriveInfo d in DriveInfo.GetDrives())
                {
                    try { if (d.IsReady) _cmbQuick.Items.Add(d.Name); } catch { }
                }
                _cmbQuick.SelectedIndex = 0;
                _cmbQuick.SelectedIndexChanged += delegate
                {
                    string sel = _cmbQuick.SelectedItem as string;
                    if (string.IsNullOrEmpty(sel)) return;
                    if (sel == "默认目录") _txtPath.Text = Program.DefaultTarget();
                    else _txtPath.Text = Path.Combine(sel, "ClassroomObserver");
                };
            }
            catch { }

            _dirError = MakeLabel(_pages[1], "", new Font("Microsoft YaHei UI", 8.5F),
                Color.FromArgb(185, 28, 28), 32, 206, 596, 38);
            MakeLabel(_pages[1],
                "程序数据（事件、设置、上传视频）保存在当前用户目录 LocalAppData\\ClassroomObserverData，不会写入 Program Files；覆盖安装会保留已有数据。",
                new Font("Microsoft YaHei UI", 8F), Color.FromArgb(107, 122, 144), 32, 248, 596, 38);
            _mediaStatus = MakeLabel(_pages[1], "", new Font("Microsoft YaHei UI", 8.5F),
                Color.FromArgb(107, 122, 144), 32, 292, 596, 40);
            string mediaFound = Program.FindMediaPack();
            if (Program.FullEmbedded)
            {
                _mediaStatus.Text = "单文件完整安装版：音频检测 + 示例视频已内嵌，无需媒体组件包。";
                _mediaStatus.ForeColor = Color.FromArgb(21, 128, 61);
            }
            else if (!Program.EnableMediaPack)
            {
                _mediaStatus.Text = "媒体组件包：本版本不安装（核心版；音频检测降级为仅视觉，示例视频不可用）";
                _mediaStatus.ForeColor = Color.FromArgb(146, 64, 14);
            }
            else if (mediaFound != null)
            {
                _mediaStatus.Text = "媒体组件包：已找到 " + Path.GetFileName(mediaFound) + "（音频检测 + 示例视频将一并安装）";
                _mediaStatus.ForeColor = Color.FromArgb(21, 128, 61);
            }
            else
            {
                _mediaStatus.Text = "媒体组件包：未找到（仅安装核心程序；音频检测将降级为仅视觉，示例视频不可用）";
                _mediaStatus.ForeColor = Color.FromArgb(146, 64, 14);
            }

            // ---- Page 3: copying files ----
            _pages[2] = MakePage();
            MakeLabel(_pages[2], "正在安装", new Font("Microsoft YaHei UI", 16F, FontStyle.Bold),
                Color.FromArgb(31, 45, 68), 30, 28, 596, 40);
            _stepLabel = MakeLabel(_pages[2], "正在复制文件…", new Font("Microsoft YaHei UI", 13F, FontStyle.Bold),
                Color.FromArgb(37, 99, 235), 32, 90, 596, 34);
            _progress = new ProgressBar();
            _progress.Style = ProgressBarStyle.Continuous;
            _progress.Minimum = 0;
            _progress.Maximum = 100;
            _progress.Location = new Point(32, 136);
            _progress.Size = new Size(596, 28);
            _pages[2].Controls.Add(_progress);
            _status = MakeLabel(_pages[2], "准备开始复制…", new Font("Microsoft YaHei UI", 9F),
                Color.FromArgb(51, 70, 95), 32, 178, 596, 46);
            MakeLabel(_pages[2], "请勿关闭窗口；复制完成后会进入安装完成页面。",
                new Font("Microsoft YaHei UI", 8.5F), Color.FromArgb(107, 122, 144), 32, 242, 596, 36);

            // ---- Page 4: finish ----
            _pages[3] = MakePage();
            MakeLabel(_pages[3], "安装完成", new Font("Microsoft YaHei UI", 20F, FontStyle.Bold),
                Color.FromArgb(31, 45, 68), 30, 22, 596, 48);
            MakeLabel(_pages[3], "请选择要执行的选项（默认全部勾选）：",
                new Font("Microsoft YaHei UI", 8.5F), Color.FromArgb(107, 122, 144), 32, 78, 596, 22);
            _cbDesktop = MakeCheck(_pages[3], "创建桌面快捷方式（公共桌面，所有用户可见）", 32, 104, shortcuts);
            _cbStartMenu = MakeCheck(_pages[3], "创建开始菜单快捷方式（公共开始菜单）", 32, 132, shortcuts);
            _cbFirewall = MakeCheck(_pages[3], "放行 Windows 防火墙（同一校园网设备可访问）", 32, 160, firewall);
            _finishStatus = MakeLabel(_pages[3], "", new Font("Microsoft YaHei UI", 8.5F),
                Color.FromArgb(107, 122, 144), 32, 202, 596, 32);
            MakeLabel(_pages[3],
                "点击“完成”后将关闭安装程序并启动课堂观察助手。首次打开教师后台需设置管理员名称和密码；IP 与端口自动获取。",
                new Font("Microsoft YaHei UI", 8.5F), Color.FromArgb(107, 122, 144), 32, 236, 596, 52);

            Panel bottom = new Panel();
            bottom.BackColor = Color.FromArgb(246, 248, 252);
            bottom.Location = new Point(0, 428);
            bottom.Size = new Size(660, 92);
            Controls.Add(bottom);
            Label footer = new Label();
            footer.Text = "课堂观察助手 · 本地运行";
            footer.Font = new Font("Microsoft YaHei UI", 8F);
            footer.ForeColor = Color.FromArgb(132, 147, 168);
            footer.AutoSize = true;
            footer.Location = new Point(24, 27);
            bottom.Controls.Add(footer);

            _btnNext = new Button();
            _btnNext.Text = "下一步";
            _btnNext.Location = new Point(532, 18);
            _btnNext.Size = new Size(104, 38);
            _btnNext.FlatStyle = FlatStyle.Flat;
            _btnNext.FlatAppearance.BorderSize = 0;
            _btnNext.BackColor = Color.FromArgb(37, 99, 235);
            _btnNext.ForeColor = Color.White;
            _btnNext.Font = new Font("Microsoft YaHei UI", 9.5F, FontStyle.Bold);
            _btnNext.Click += OnNext;
            bottom.Controls.Add(_btnNext);
            AcceptButton = _btnNext;

            Label betaWarning = new Label();
            betaWarning.Text = "此程序仍处于测试版，出现问题请及时反馈";
            betaWarning.Font = new Font("Microsoft YaHei UI", 7.5F);
            betaWarning.ForeColor = Color.FromArgb(220, 38, 38);
            betaWarning.BackColor = Color.Transparent;
            betaWarning.AutoSize = false;
            betaWarning.TextAlign = ContentAlignment.MiddleRight;
            betaWarning.Location = new Point(280, 60);
            betaWarning.Size = new Size(356, 20);
            bottom.Controls.Add(betaWarning);

            ShowPage(0);
            FormClosing += OnClosing;
        }

        private Panel MakePage()
        {
            Panel page = new Panel();
            page.Location = new Point(0, 72);
            page.Size = new Size(660, 356);
            page.BackColor = Color.FromArgb(246, 248, 252);
            page.Visible = false;
            Controls.Add(page);
            return page;
        }

        private static Label MakeLabel(Control parent, string text, Font font, Color color, int x, int y, int w, int h)
        {
            Label label = new Label();
            label.Text = text;
            label.Font = font;
            label.ForeColor = color;
            label.BackColor = Color.Transparent;
            label.AutoSize = false;
            label.Location = new Point(x, y);
            label.Size = new Size(w, h);
            parent.Controls.Add(label);
            return label;
        }

        private static CheckBox MakeCheck(Control parent, string text, int x, int y, bool isChecked)
        {
            CheckBox cb = new CheckBox();
            cb.Text = text;
            cb.Font = new Font("Microsoft YaHei UI", 8.5F);
            cb.ForeColor = Color.FromArgb(45, 60, 82);
            cb.Checked = isChecked;
            cb.AutoSize = true;
            cb.Location = new Point(x, y);
            parent.Controls.Add(cb);
            return cb;
        }

        private void ShowPage(int page)
        {
            _page = page;
            for (int i = 0; i < _pages.Length; i++) _pages[i].Visible = (i == page);
            if (page == 2)
            {
                _btnNext.Visible = false;
            }
            else
            {
                _btnNext.Visible = true;
                _btnNext.Enabled = true;
                _btnNext.Text = (page == 3) ? "完成" : "下一步";
            }
        }

        private void LogFromWorker(string message)
        {
            Program.WriteLog(message);
        }

        private void OnNext(object sender, EventArgs e)
        {
            if (_installing || _finishing) return;
            if (_failed)
            {
                Close();
                return;
            }
            if (_page == 0)
            {
                ShowPage(1);
                _txtPath.Focus();
                _txtPath.SelectAll();
            }
            else if (_page == 1)
            {
                StartInstall();
            }
            else if (_page == 3)
            {
                FinishInstall();
            }
        }

        private void StartInstall()
        {
            string chosen = _txtPath.Text.Trim();
            if (string.IsNullOrEmpty(chosen))
            {
                _dirError.Text = "请填写安装目录。";
                return;
            }
            try { chosen = Path.GetFullPath(chosen); }
            catch (Exception)
            {
                _dirError.Text = "安装目录格式无效，请重新填写。";
                return;
            }
            if (File.Exists(chosen))
            {
                _dirError.Text = "该路径是一个文件，请填写目录。";
                return;
            }
            _dirError.Text = "";
            _target = chosen;
            _exe = Path.Combine(_target, Program.AppExe);
            _failed = false;
            _installing = true;
            Program.WriteLog("=== " + Program.AppName + " v" + Program.AppVersion + " 安装开始 ===");
            Program.WriteLog("安装目录：" + _target);
            _btnNext.Visible = false;
            _stepLabel.Text = "正在复制文件…";
            _stepLabel.ForeColor = Color.FromArgb(37, 99, 235);
            _status.Text = "准备开始复制…";
            _progress.Value = 0;
            ShowPage(2);
            Thread t = new Thread(delegate()
            {
                try
                {
                    string exe = Program.ExtractPayload(_target, LogFromWorker, ProgressFromWorker, StepFromWorker);
                    string mediaPack = Program.EnableMediaPack ? Program.FindMediaPack() : null;
                    _mediaFound = false;
                    _mediaError = "";
                    if (mediaPack != null)
                    {
                        try
                        {
                            Program.ExtractMediaPack(_target, mediaPack, LogFromWorker, ProgressFromWorker, StepFromWorker);
                            _mediaFound = true;
                        }
                        catch (Exception ex)
                        {
                            _mediaError = ex.Message;
                            Program.WriteLog("媒体组件安装失败：" + ex.Message);
                        }
                    }
                    else
                    {
                        Program.WriteLog(Program.EnableMediaPack
                            ? "未找到媒体组件包 " + Program.MediaPackName + "：仅安装核心程序。"
                            : (Program.FullEmbedded
                                ? "单文件完整安装版：媒体组件（音频检测/示例视频）已内嵌，无需媒体包。"
                                : "核心版安装：不安装媒体组件包（无音频检测/示例视频）。"));
                    }
                    try { BeginInvoke(new Action<string>(OnExtracted), exe); } catch { }
                }
                catch (Exception ex)
                {
                    try { BeginInvoke(new Action<Exception>(OnInstallFailed), ex); } catch { }
                }
            });
            t.IsBackground = true;
            t.Start();
        }

        private void ProgressFromWorker(int done, int total)
        {
            if (IsDisposed) return;
            try { BeginInvoke(new Action<int, int>(UpdateProgress), done, total); } catch { }
        }

        private void StepFromWorker(string message)
        {
            if (IsDisposed) return;
            try { BeginInvoke(new Action<string>(UpdateStep), message); } catch { }
        }

        private void UpdateStep(string message)
        {
            if (IsDisposed) return;
            _stepLabel.Text = message;
            try { _progress.Value = 0; } catch { }
        }

        private void UpdateProgress(int done, int total)
        {
            if (IsDisposed) return;
            _status.Text = "已复制 " + done + " / " + total + " 个文件（请勿关闭窗口）";
            try { _progress.Value = total > 0 ? Math.Min(100, (int)(done * 100L / total)) : 0; } catch { }
        }

        private void OnExtracted(string exe)
        {
            if (IsDisposed) return;
            _exe = exe;
            _installing = false;
            _progress.Value = 100;
            Program.WriteLog("程序文件复制完成。");
            if (_mediaFound)
            {
                _finishStatus.ForeColor = Color.FromArgb(21, 128, 61);
                _finishStatus.Text = "已自动安装媒体组件（音频检测 + 示例视频）。";
            }
            else if (!string.IsNullOrEmpty(_mediaError))
            {
                _finishStatus.ForeColor = Color.FromArgb(146, 64, 14);
                _finishStatus.Text = "媒体组件安装失败：" + _mediaError + "（核心可用；请把媒体包放在安装程序旁重新安装补齐）";
            }
            else if (Program.FullEmbedded)
            {
                _finishStatus.ForeColor = Color.FromArgb(21, 128, 61);
                _finishStatus.Text = "单文件完整安装版：音频检测 + 示例视频已内嵌。";
            }
            else if (!Program.EnableMediaPack)
            {
                _finishStatus.ForeColor = Color.FromArgb(146, 64, 14);
                _finishStatus.Text = "本版本为核心版（未安装媒体包）：仅核心程序；音频降级为仅视觉，示例视频不可用。";
            }
            else
            {
                _finishStatus.ForeColor = Color.FromArgb(146, 64, 14);
                _finishStatus.Text = "未找到媒体组件包：本次仅安装核心程序；音频将降级为仅视觉，示例视频不可用。";
            }
            ShowPage(3);
            _btnNext.Focus();
        }

        private void OnInstallFailed(Exception ex)
        {
            if (IsDisposed) return;
            _installing = false;
            _failed = true;
            string msg = (ex is UnauthorizedAccessException)
                ? ex.Message + " 请确认以管理员身份运行安装程序（UAC 已允许），或选择可写目录（例如 D:\\ClassroomObserver）。"
                : ex.Message;
            Program.WriteLog("安装失败：" + msg);
            ShowPage(2);
            _stepLabel.Text = "安装失败";
            _stepLabel.ForeColor = Color.FromArgb(185, 28, 28);
            _status.Text = msg;
            _btnNext.Text = "关闭";
            _btnNext.Visible = true;
            _btnNext.Enabled = true;
        }

        private void FinishInstall()
        {
            if (_installing || _finishing) return;
            bool desktop = _cbDesktop.Checked;
            bool startMenu = _cbStartMenu.Checked;
            bool firewall = _cbFirewall.Checked;
            _finishing = true;
            _btnNext.Enabled = false;
            _finishStatus.ForeColor = Color.FromArgb(107, 122, 144);
            _finishStatus.Text = "正在完成快捷方式/防火墙设置…";
            Program.WriteLog("完成选项：desktop=" + desktop + " startmenu=" + startMenu + " firewall=" + firewall);
            Thread t = new Thread(delegate()
            {
                bool sc = true;
                bool fw = true;
                try { if (desktop || startMenu) sc = Program.CreateShortcuts(_target, _exe, desktop, startMenu, LogFromWorker); } catch { sc = false; }
                try { if (firewall) fw = Program.InstallFirewall(_exe, LogFromWorker); } catch { fw = false; }
                if (desktop || startMenu || firewall) Program.RefreshShellIcons();
                try { BeginInvoke(new Action<bool, bool>(OnOptionsDone), sc, fw); } catch { }
            });
            t.IsBackground = true;
            t.Start();
        }

        private void OnOptionsDone(bool shortcutsOk, bool firewallOk)
        {
            if (IsDisposed) return;
            _finishing = false;
            if (!shortcutsOk && (_cbDesktop.Checked || _cbStartMenu.Checked))
            {
                _finishStatus.ForeColor = Color.FromArgb(185, 28, 28);
                _finishStatus.Text = "快捷方式创建失败；仍会启动程序，可手动运行安装目录中的 " + Program.AppExe + "。";
            }
            else if (!firewallOk && _cbFirewall.Checked)
            {
                _finishStatus.ForeColor = Color.FromArgb(146, 64, 14);
                _finishStatus.Text = "防火墙未放行；如其他设备打不开，启动后可在后台点击“放行端口（管理员）”。";
            }
            else
            {
                _finishStatus.ForeColor = Color.FromArgb(107, 122, 144);
                _finishStatus.Text = "正在启动课堂观察助手…";
            }
            Program.RefreshShellIcons();
            bool launched = Program.LaunchApp(_exe, _target, LogFromWorker);
            if (launched)
            {
                Close();
            }
            else
            {
                _btnNext.Enabled = true;
                _finishStatus.ForeColor = Color.FromArgb(185, 28, 28);
                _finishStatus.Text = "程序已安装，但自动启动失败；请手动运行安装目录中的 " + Program.AppExe + "。";
            }
        }

        private void OnClosing(object sender, FormClosingEventArgs e)
        {
            if (_installing || _finishing)
            {
                e.Cancel = true;
            }
        }
    }
}
