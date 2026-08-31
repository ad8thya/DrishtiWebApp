import cv2
import insightface
import os

app = insightface.app.FaceAnalysis(name="buffalo_l")
app.prepare(ctx_id=-1)

video_path = "input.mp4"
out_dir = "output_faces"
os.makedirs(out_dir, exist_ok=True)

cap = cv2.VideoCapture(video_path)
frame_idx = 0
saved = 0

while True:
    ret, frame = cap.read()
    if not ret:
        break
    if frame_idx % 10 == 0:
        faces = app.get(frame)
        for i, face in enumerate(faces):
            x1, y1, x2, y2 = face.bbox.astype(int)
            crop = frame[max(0,y1):y2, max(0,x1):x2]
            if crop.size > 0:
                cv2.imwrite(f"{out_dir}/frame{frame_idx}_face{i}.jpg", crop)
                saved += 1
    frame_idx += 1

cap.release()
print(f"Done. {saved} face crops saved to {out_dir}/")
