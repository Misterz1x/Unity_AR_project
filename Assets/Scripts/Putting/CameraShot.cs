using System;
using UnityEngine;

namespace ARGolf.Putting
{
    /// <summary>
    /// A putt measured by the camera tracker (tracker/ball_tracker): speed and angle off the mat's long axis.
    /// The mat's axis stands for the aim arrow in the game, so the launch direction is the aim turned by that angle.
    /// </summary>
    public static class CameraShot
    {
        /// <summary>Turns a floor direction (x = world X, y = world Z) by degrees; + = to the right (clockwise from above).</summary>
        public static Vector2 Rotate(Vector2 direction, float degrees)
        {
            float a = degrees * Mathf.Deg2Rad;
            float c = Mathf.Cos(a), s = Mathf.Sin(a);
            return new Vector2(direction.x * c + direction.y * s, -direction.x * s + direction.y * c);
        }

        public static LaunchResult ToLaunch(float speed, float angleDegrees, Vector2 aim, double timestamp) =>
            new LaunchResult(speed, Rotate(aim, angleDegrees), timestamp);
    }

    /// <summary>One UDP message from the tracker (JSON). type = "shot" or "status".</summary>
    [Serializable]
    public class TrackerMessage
    {
        public string type;

        // shot
        public float speed;        // m/s at impact
        public float angle;        // degrees off the mat axis, + = right
        public int points;         // ball positions used
        public float deceleration; // m/s^2 measured on the mat
        public double time;        // tracker clock (s)

        // status
        public string state;       // searching, ready, rolling, cooldown, no_camera, stopped
        public float fps;
        public string message;

        public bool IsShot => type == "shot";
        public bool IsStatus => type == "status";

        /// <summary>Null if the text is not a valid message.</summary>
        public static TrackerMessage Parse(string json)
        {
            if (string.IsNullOrWhiteSpace(json)) return null;
            try
            {
                var m = JsonUtility.FromJson<TrackerMessage>(json);
                return m != null && (m.IsShot || m.IsStatus) ? m : null;
            }
            catch (ArgumentException)
            {
                return null;
            }
        }
    }
}
