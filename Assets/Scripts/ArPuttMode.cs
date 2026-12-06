using ARGolf.Putting;
using UnityEngine;

/// <summary>
/// "Switch to AR" button: real putts measured by the camera tracker launch the virtual ball.
/// The mat's long axis stands for the aim arrow (turn it with A / D); the tracker's angle is added to it.
/// Draws its own on-screen panel (IMGUI, bottom right): button, tracker status and camera preview.
/// </summary>
public class ArPuttMode : MonoBehaviour
{
    public TrackerLink link;
    public AimPowerLauncher launcher;
    public VirtualBall ball;

    [Tooltip("Width of the camera preview as a part of the screen width.")]
    [Range(0.1f, 0.5f)] public float previewWidth = 0.28f;

    public bool Active { get; private set; }

    bool holed;
    Vector3 holedAt;
    string lastShot = "";
    string note = "";

    void OnEnable()
    {
        link.ShotReceived += OnShot;
        ball.Finished += OnFinished;
    }

    void OnDisable()
    {
        link.ShotReceived -= OnShot;
        ball.Finished -= OnFinished;
    }

    public void SetActive(bool on)
    {
        if (on == Active) return;
        Active = on;
        if (on)
        {
            if (launcher.CurrentPhase != AimPowerLauncher.Phase.Idle) launcher.Cancel();
            link.Connect();
            note = "";
        }
        else
        {
            link.Disconnect();
        }
        launcher.ExternalAim = false;
    }

    void Update()
    {
        // A new putt was set up (N, R, G ...): the ball was moved after it was holed.
        if (holed && (ball.transform.position - holedAt).sqrMagnitude > 1e-4f) holed = false;
        launcher.ExternalAim = Active && !ball.IsRolling && !holed;
    }

    void OnFinished(RollResult r)
    {
        holed = r.Holed;
        holedAt = ball.transform.position;
    }

    void OnShot(TrackerMessage shot)
    {
        string side = shot.angle >= 0f ? "right" : "left";
        lastShot = $"Last putt: {shot.speed:F2} m/s, {Mathf.Abs(shot.angle):F1}° {side} ({shot.points} frames)";
        if (!Active) return;
        if (ball.IsRolling) { note = "Putt ignored: the virtual ball is still rolling."; return; }
        if (holed) { note = "Putt ignored: holed. Press N for the next putt."; return; }
        note = launcher.LaunchExternal(shot.speed, shot.angle, Time.timeAsDouble) ? "" : "Putt ignored: finish the keyboard putt first.";
    }

    void OnDestroy()
    {
        if (Active) link.Disconnect();
    }

    // ------------------------------------------------------------------ on-screen panel (bottom right)

    void OnGUI()
    {
        float scale = Mathf.Clamp(Screen.height / 900f, 0.65f, 2.5f);
        int font = Mathf.RoundToInt(13f * scale);
        float margin = 10f * scale;
        float width = Mathf.Max(Screen.width * previewWidth, 220f * scale);
        float x = Screen.width - margin - width;
        float y = Screen.height - margin;

        var box = new GUIStyle(GUI.skin.box)
        {
            alignment = TextAnchor.UpperLeft, wordWrap = true, richText = true, fontSize = font,
            padding = new RectOffset((int)(8 * scale), (int)(8 * scale), (int)(6 * scale), (int)(6 * scale)),
        };

        if (Active)
        {
            Texture2D preview = link.Preview;
            if (preview != null && link.TrackerAlive)
            {
                float h = width * preview.height / Mathf.Max(1f, preview.width);
                y -= h;
                GUI.DrawTexture(new Rect(x, y, width, h), preview, ScaleMode.ScaleToFit);
                y -= margin * 0.5f;
            }

            string text = StatusText();
            float textH = box.CalcHeight(new GUIContent(text), width);
            y -= textH;
            GUI.Box(new Rect(x, y, width, textH), text, box);
            y -= margin * 0.5f;
        }

        var button = new GUIStyle(GUI.skin.button) { fontSize = Mathf.RoundToInt(font * 1.15f), fontStyle = FontStyle.Bold };
        float buttonH = 2.4f * font;
        y -= buttonH;
        if (GUI.Button(new Rect(x, y, width, buttonH), Active ? "Switch to keyboard" : "Switch to AR (camera)", button))
            SetActive(!Active);
    }

    string StatusText()
    {
        string state;
        if (!link.Connected)
            state = "<b>Could not open the UDP ports.</b> Is another copy running?";
        else if (!link.TrackerAlive)
            state = "<b>Waiting for the tracker...</b>" +
                    (string.IsNullOrEmpty(link.ProcessOutput) ? "" : $"\n<i>{link.ProcessOutput}</i>");
        else
        {
            TrackerMessage s = link.LastStatus;
            state = s == null ? "Tracker connected." : s.state switch
            {
                "searching" => "Put the ball on the mat.",
                "ready" => "<b>Ready: putt!</b>",
                "rolling" => "Measuring...",
                "cooldown" => "Putt measured.",
                "no_camera" => "<b>No camera image.</b>",
                "stopped" => "Tracker stopped.",
                _ => s.state,
            };
            if (s != null)
            {
                state += $"   ({s.fps:F0} fps)";
                if (!string.IsNullOrEmpty(s.message)) state += $"\n{s.message}";
            }
        }

        string text = state + "\nA / D: turn the arrow. The mat points along the arrow.";
        if (!string.IsNullOrEmpty(lastShot)) text += $"\n{lastShot}";
        if (!string.IsNullOrEmpty(note)) text += $"\n<b>{note}</b>";
        return text;
    }
}
