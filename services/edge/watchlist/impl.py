import insightface
import numpy as np

class RealWatchlistMatcher:
    def __init__(self, threshold: float = 0.4):
        self.app = insightface.app.FaceAnalysis(name="buffalo_l")
        self.app.prepare(ctx_id=-1)
        self.threshold = threshold

    def match(self, observations, watchlist_embeddings):
        results = []
        for obs in observations:
            faces = self.app.get(obs.frame)  # depends how you're feeding frames in
            for face in faces:
                for entry in watchlist_embeddings:
                    sim = self._cosine_sim(face.embedding, entry["embedding"])
                    if sim > self.threshold:
                        results.append({
                            "obs_id": obs.obs_id,
                            "watchlist_id": entry["id"],
                            "similarity": sim,
                        })
        return results

    @staticmethod
    def _cosine_sim(a, b):
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))