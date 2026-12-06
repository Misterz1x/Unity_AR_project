using NUnit.Framework;
using UnityEngine;

namespace ARGolf.Putting.Tests
{
    public class CameraShotTests
    {
        const float Eps = 1e-4f;

        [Test]
        public void PositiveAngleTurnsRight()
        {
            // Aim along +Z (world forward); +90 deg = to the right = +X.
            Vector2 d = CameraShot.Rotate(new Vector2(0f, 1f), 90f);
            Assert.AreEqual(1f, d.x, Eps);
            Assert.AreEqual(0f, d.y, Eps);
        }

        [Test]
        public void RotationMatchesUnityYaw()
        {
            var aim = new Vector2(0.6f, 0.8f);
            Vector3 expected = Quaternion.Euler(0f, 7.5f, 0f) * new Vector3(aim.x, 0f, aim.y);
            Vector2 d = CameraShot.Rotate(aim, 7.5f);
            Assert.AreEqual(expected.x, d.x, Eps);
            Assert.AreEqual(expected.z, d.y, Eps);
        }

        [Test]
        public void ToLaunchKeepsSpeedAndUnitDirection()
        {
            LaunchResult l = CameraShot.ToLaunch(1.82f, -1.5f, new Vector2(0f, 1f), 3.0);
            Assert.AreEqual(1.82f, l.Speed, Eps);
            Assert.AreEqual(1f, l.Direction.magnitude, Eps);
            Assert.Less(l.Direction.x, 0f); // left
        }

        [Test]
        public void ParsesShotAndStatus()
        {
            var shot = TrackerMessage.Parse("{\"type\": \"shot\", \"speed\": 1.82, \"angle\": -0.6, \"points\": 9, \"deceleration\": 0.7, \"time\": 12.345}");
            Assert.IsNotNull(shot);
            Assert.IsTrue(shot.IsShot);
            Assert.AreEqual(1.82f, shot.speed, Eps);
            Assert.AreEqual(-0.6f, shot.angle, Eps);
            Assert.AreEqual(9, shot.points);

            var status = TrackerMessage.Parse("{\"type\": \"status\", \"state\": \"ready\", \"fps\": 29.8, \"message\": \"\"}");
            Assert.IsNotNull(status);
            Assert.IsTrue(status.IsStatus);
            Assert.AreEqual("ready", status.state);
        }

        [Test]
        public void RejectsGarbage()
        {
            Assert.IsNull(TrackerMessage.Parse("not json"));
            Assert.IsNull(TrackerMessage.Parse("{\"type\": \"other\"}"));
            Assert.IsNull(TrackerMessage.Parse(""));
        }
    }
}
