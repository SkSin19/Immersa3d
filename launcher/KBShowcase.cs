// KB West Walk showcase launcher.
// Starts the live Unreal project full-screen in game mode, so whatever was last built in KBWestWalk
// (levels, materials, UI code) is exactly what opens - no re-packaging needed after changes.
//
//   "KB West Walk Showcase.exe"            full-screen, quality picked from the GPU
//   "KB West Walk Showcase.exe" -windowed  1600x900 window
//   "KB West Walk Showcase.exe" -high      force the RTX quality profile
//   "KB West Walk Showcase.exe" -low       force the low-end profile (integrated / 4 GB GPUs)
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Management;
using System.Text.RegularExpressions;
using System.Windows.Forms;

static class KBShowcase
{
    // RTX profile: native resolution (TSR still anti-aliases), finer shadows, longer view distance.
    // Hardware ray-traced Lumen is already enabled in DefaultEngine.ini and switches on by itself on RT GPUs.
    const string HighCmds = "r.ScreenPercentage 100, r.Shadow.Virtual.ResolutionLodBiasDirectional -1, " +
                            "r.ViewDistanceScale 2, r.Lumen.ScreenProbeGather.ShortRangeAO.HardwareRayTracing 1, " +
                            "r.LumenScene.SurfaceCache.CardTexelDensityScale 100, t.MaxFPS 120";

    [STAThread]
    static int Main(string[] args)
    {
        string exeDir = AppDomain.CurrentDomain.BaseDirectory;
        string proj = FindProject(exeDir);
        if (proj == null) { Fail(@"Could not find KBWestWalk\KBWestWalk.uproject next to this launcher."); return 1; }
        string editor = FindEngine();
        if (editor == null)
        {
            Fail("Unreal Engine 5.8 was not found on this PC.\n\nInstall it from the Epic Games Launcher " +
                 "(Unreal Engine > Library > +), then run setup.ps1 once. See README.md.");
            return 2;
        }
        string projDir = Path.GetDirectoryName(proj);
        string dll = Path.Combine(projDir, @"Binaries\Win64\UnrealEditor-KBWestWalk.dll");
        if (!File.Exists(dll))
        {
            Fail("The project code has not been compiled on this PC yet.\n\nRun setup.ps1 once (see README.md).");
            return 4;
        }

        Func<string, bool> Has = a => args.Any(x => x.Equals(a, StringComparison.OrdinalIgnoreCase));
        string mode = Has("-windowed") ? "-windowed -ResX=1600 -ResY=900" : "-fullscreen";
        bool high = Has("-high") || (!Has("-low") && IsRtx());
        string extra = high ? " -ExecCmds=\"" + HighCmds + "\"" : "";

        var psi = new ProcessStartInfo(editor, "\"" + proj + "\" -game " + mode + " -nosound -NoVerifyGC" + extra)
        {
            UseShellExecute = false,
            WorkingDirectory = projDir,
        };
        // share the project's shader/derived-data cache with the build scripts (fast start, no recompiles)
        psi.EnvironmentVariables["UE-LocalDataCachePath"] = Path.Combine(projDir, "DerivedDataCache");
        try { Process.Start(psi); }
        catch (Exception e) { Fail("Could not start Unreal Engine:\n" + e.Message); return 3; }
        return 0;
    }

    static bool IsRtx()
    {
        try
        {
            using (var s = new ManagementObjectSearcher("SELECT Name FROM Win32_VideoController"))
                foreach (ManagementObject o in s.Get())
                {
                    string n = (o["Name"] ?? "").ToString();
                    if (Regex.IsMatch(n, @"RTX|Radeon RX [6-9]\d{3}|Arc A\d", RegexOptions.IgnoreCase)) return true;
                }
        }
        catch { }
        return false;
    }

    static string FindProject(string start)
    {
        var d = new DirectoryInfo(start);
        for (int i = 0; i < 4 && d != null; i++, d = d.Parent)
        {
            string p = Path.Combine(d.FullName, "KBWestWalk", "KBWestWalk.uproject");
            if (File.Exists(p)) return p;
            p = Path.Combine(d.FullName, "KBWestWalk.uproject");
            if (File.Exists(p)) return p;
        }
        return null;
    }

    static string FindEngine()
    {
        var dirs = new System.Collections.Generic.List<string>();
        // 1) wherever the Epic Games Launcher says it installed UE 5.x
        try
        {
            string dat = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
                                      @"Epic\UnrealEngineLauncher\LauncherInstalled.dat");
            if (File.Exists(dat))
                foreach (Match m in Regex.Matches(File.ReadAllText(dat), "\"InstallLocation\"\\s*:\\s*\"([^\"]+)\""))
                    dirs.Add(m.Groups[1].Value.Replace(@"\\", @"\"));
        }
        catch { }
        // 2) the usual folders
        var roots = new[] {
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "Epic Games"),
            @"C:\Program Files\Epic Games", @"D:\Epic Games", @"E:\Epic Games", @"D:\" };
        foreach (var r in roots.Where(Directory.Exists))
        {
            try { dirs.AddRange(Directory.GetDirectories(r, "UE_5*")); } catch { }
        }
        return dirs.Where(d => Path.GetFileName(d.TrimEnd('\\')).StartsWith("UE_5", StringComparison.OrdinalIgnoreCase))
            .Select(d => Path.Combine(d, @"Engine\Binaries\Win64\UnrealEditor.exe"))
            .Where(File.Exists)
            .OrderByDescending(p => p)
            .FirstOrDefault();
    }

    static void Fail(string msg) { MessageBox.Show(msg, "KB West Walk", MessageBoxButtons.OK, MessageBoxIcon.Error); }
}
