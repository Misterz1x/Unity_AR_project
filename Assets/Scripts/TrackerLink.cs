using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using ARGolf.Putting;
using UnityEngine;
using Debug = UnityEngine.Debug;

/// <summary>
/// Connection to the Python ball tracker (tracker/ball_tracker) over UDP on this PC.
/// Receives shots and status (port 5005) and the camera preview as JPEG (port 5006),
/// sends a heartbeat (port 5007). Can start the tracker itself with `uv run`.
/// </summary>
public class TrackerLink : MonoBehaviour
{
    [Header("Ports (same as tracker/ball_tracker/settings.py)")]
    public int messagePort = 5005;
    public int previewPort = 5006;
    public int controlPort = 5007;

    [Header("Starting the tracker")]
    [Tooltip("Start the tracker when Connect() is called. Off = start it yourself in a terminal.")]
    public bool startTracker = true;
    public string command = "uv";
    public string arguments = "run python -m ball_tracker run --exit-without-unity";
    [Tooltip("Folder with the tracker's pyproject.toml, relative to the Unity project folder.")]
    public string trackerFolder = "tracker";

    [Tooltip("Seconds without a status message before the tracker counts as lost.")]
    public float timeout = 2f;

    public event Action<TrackerMessage> ShotReceived;

    public bool Connected { get; private set; }
    public TrackerMessage LastStatus { get; private set; }
    public bool TrackerAlive => Connected && Time.unscaledTime - lastMessageTime < timeout;
    public Texture2D Preview { get; private set; }
    /// <summary>Last lines the tracker printed (errors included), for the status panel.</summary>
    public string ProcessOutput => processOutput;

    UdpClient messages, preview, control;
    Thread messageThread, previewThread;
    readonly ConcurrentQueue<string> messageQueue = new ConcurrentQueue<string>();
    volatile byte[] latestJpeg;
    float lastMessageTime = -999f, lastHeartbeat;
    Process process;
    volatile string processOutput = "";

    public void Connect()
    {
        if (Connected) return;
        try
        {
            messages = new UdpClient(new IPEndPoint(IPAddress.Loopback, messagePort));
            preview = new UdpClient(new IPEndPoint(IPAddress.Loopback, previewPort));
            control = new UdpClient();
        }
        catch (SocketException e)
        {
            Debug.LogError($"[TrackerLink] Could not open UDP ports {messagePort}/{previewPort}: {e.Message}");
            Close();
            return;
        }
        Connected = true;
        lastMessageTime = Time.unscaledTime;
        messageThread = StartReceiver(messages, bytes => messageQueue.Enqueue(Encoding.UTF8.GetString(bytes)));
        previewThread = StartReceiver(preview, bytes => latestJpeg = bytes);
        if (startTracker) StartProcess();
    }

    public void Disconnect()
    {
        StopProcess();
        Close();
    }

    Thread StartReceiver(UdpClient client, Action<byte[]> onData)
    {
        var thread = new Thread(() =>
        {
            var any = new IPEndPoint(IPAddress.Any, 0);
            while (true)
            {
                try { onData(client.Receive(ref any)); }
                catch (SocketException) { if (!Connected) return; } // closed, or a reset from an old packet
                catch (ObjectDisposedException) { return; }
            }
        }) { IsBackground = true };
        thread.Start();
        return thread;
    }

    void Update()
    {
        if (!Connected) return;

        while (messageQueue.TryDequeue(out string json))
        {
            TrackerMessage m = TrackerMessage.Parse(json);
            if (m == null) continue;
            lastMessageTime = Time.unscaledTime;
            if (m.IsStatus) LastStatus = m;
            else ShotReceived?.Invoke(m);
        }

        byte[] jpg = latestJpeg;
        if (jpg != null)
        {
            latestJpeg = null;
            if (Preview == null) Preview = new Texture2D(2, 2, TextureFormat.RGB24, false);
            Preview.LoadImage(jpg); // resizes the texture to the JPEG
        }

        if (Time.unscaledTime - lastHeartbeat > 0.5f)
        {
            lastHeartbeat = Time.unscaledTime;
            try { control.Send(new byte[] { 1 }, 1, new IPEndPoint(IPAddress.Loopback, controlPort)); }
            catch (SocketException) { }
        }
    }

    void StartProcess()
    {
        if (process != null && !process.HasExited) return;
        string folder = Path.GetFullPath(Path.Combine(Application.dataPath, "..", trackerFolder));
        if (!Directory.Exists(folder))
        {
            processOutput = $"Tracker folder not found: {folder}";
            return;
        }
        try
        {
            var info = new ProcessStartInfo(command, arguments)
            {
                WorkingDirectory = folder,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
            };
            info.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";
            process = new Process { StartInfo = info, EnableRaisingEvents = true };
            process.OutputDataReceived += (_, e) => AddOutput(e.Data);
            process.ErrorDataReceived += (_, e) => AddOutput(e.Data);
            process.Start();
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
            processOutput = "Starting tracker...";
        }
        catch (Exception e)
        {
            process = null;
            processOutput = $"Could not start '{command}': {e.Message}. Start the tracker yourself (see tracker/README.md).";
        }
    }

    void AddOutput(string line)
    {
        if (string.IsNullOrWhiteSpace(line)) return;
        Debug.Log($"[Tracker] {line}");
        string all = processOutput + "\n" + line;
        string[] lines = all.Split('\n');
        processOutput = string.Join("\n", lines, Math.Max(0, lines.Length - 4), Math.Min(4, lines.Length)).Trim();
    }

    void StopProcess()
    {
        // The tracker quits by itself when the heartbeat stops (--exit-without-unity); this is the backup.
        if (process == null) return;
        try { if (!process.HasExited) process.Kill(); }
        catch (Exception) { }
        process.Dispose();
        process = null;
    }

    void Close()
    {
        Connected = false;
        messages?.Close();
        preview?.Close();
        control?.Close();
        messages = preview = control = null;
        LastStatus = null;
    }

    void OnDestroy()
    {
        Disconnect();
        if (Preview != null) Destroy(Preview);
    }

    void OnApplicationQuit() => Disconnect();
}
