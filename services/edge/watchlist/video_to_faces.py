import cv2
import insightface
import numpy as np
import os

app = insightface.app.FaceAnalysis(name="buffalo_l")
app.prepare(ctx_id=-1)

wanted_img = cv2.imread("wanted_photo.jpg")
if wanted_img is None:
    print("ERROR: wanted_photo.jpg could not be read — check it exists and is a valid image")
    exit()

wanted_faces = app.get(wanted_img)
print(f"Faces found in wanted photo: {len(wanted_faces)}")
if not wanted_faces:
    print("No face found in wanted photo")
    exit()
wanted_embedding = wanted_faces[0].embedding

video_path = "input.mp4"
cap = cv2.VideoCapture(video_path)
if not cap.isOpened():
    print("ERROR: could not open input.mp4")
    exit()

frame_idx = 0
THRESHOLD = 0.4

def cosine_sim(a, b):
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

best_sim = -1
while True:
    ret, frame = cap.read()
    if not ret:
        break
    if frame_idx % 10 == 0:
        faces = app.get(frame)
        for face in faces:
            sim = cosine_sim(wanted_embedding, face.embedding)
            best_sim = max(best_sim, sim)
            if sim > THRESHOLD:
                x1, y1, x2, y2 = face.bbox.astype(int)
                crop = frame[max(0,y1):y2, max(0,x1):x2]
                fname = f"MATCH_frame{frame_idx}_sim{sim:.2f}.jpg"
                cv2.imwrite(fname, crop)
                print(f"Possible match at frame {frame_idx}, confidence {sim:.2f}")
    frame_idx += 1

cap.release()
print(f"Done. Processed {frame_idx} frames. Best similarity seen: {best_sim:.3f}")