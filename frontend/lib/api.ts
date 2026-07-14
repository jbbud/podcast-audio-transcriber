import type {
  Chunk,
  ChunkUpdate,
  DatasetExport,
  Episode,
  EpisodeSplit,
  GenerateChunkTurnsResponse,
  IngestResponse,
  Job,
  Segment,
  SpeakerTurn,
  TrainingReadiness,
  UiConfig,
} from "@/types/episodes";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8010";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let message = `Request failed with ${response.status}`;
    try {
      const body = await response.json();
      message = body.detail ?? message;
    } catch {
      // Keep the status-based message when the response is not JSON.
    }
    throw new Error(message);
  }

  return response.json() as Promise<T>;
}

export function listEpisodes(): Promise<Episode[]> {
  return request<Episode[]>("/api/episodes");
}

export function getEpisode(episodeId: number): Promise<Episode> {
  return request<Episode>(`/api/episodes/${episodeId}`);
}

export function listEpisodeSegments(episodeId: number): Promise<Segment[]> {
  return request<Segment[]>(`/api/episodes/${episodeId}/segments`);
}

export function listEpisodeSpeakerTurns(
  episodeId: number,
): Promise<SpeakerTurn[]> {
  return request<SpeakerTurn[]>(`/api/episodes/${episodeId}/speaker-turns`);
}

export function listEpisodeChunks(episodeId: number): Promise<Chunk[]> {
  return request<Chunk[]>(`/api/episodes/${episodeId}/chunks`);
}

export function getChunkAudioUrl(chunkId: number): string {
  return `${API_BASE_URL}/api/chunks/${chunkId}/audio`;
}

export function getJob(jobId: number): Promise<Job> {
  return request<Job>(`/api/jobs/${jobId}`);
}

export function updateChunk(
  chunkId: number,
  payload: ChunkUpdate,
): Promise<Chunk> {
  return request<Chunk>(`/api/chunks/${chunkId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function ingestRss(rssFeedUrl: string): Promise<IngestResponse> {
  const trimmedFeedUrl = rssFeedUrl.trim();
  return request<IngestResponse>("/api/ingest/rss", {
    method: "POST",
    body: JSON.stringify({ rss_feed_url: trimmedFeedUrl || null }),
  });
}

export function createDatasetExport(): Promise<DatasetExport> {
  return request<DatasetExport>("/api/exports/dataset", {
    method: "POST",
  });
}

export function getLatestDatasetExport(): Promise<DatasetExport | null> {
  return request<DatasetExport | null>("/api/exports/latest");
}

export function getTrainingReadiness(): Promise<TrainingReadiness> {
  return request<TrainingReadiness>("/api/training/readiness");
}

export function getUiConfig(): Promise<UiConfig> {
  return request<UiConfig>("/api/config/ui");
}

export function getDatasetExportFileUrl(split: string, exportId?: string): string {
  if (exportId) {
    return `${API_BASE_URL}/api/exports/files/${exportId}/${split}`;
  }
  return `${API_BASE_URL}/api/exports/files/${split}`;
}

export function updateEpisodeSplit(
  episodeId: number,
  split: EpisodeSplit,
): Promise<Episode> {
  return request<Episode>(`/api/episodes/${episodeId}/split`, {
    method: "PATCH",
    body: JSON.stringify({ split }),
  });
}

export function updateEpisodeSpeakerMap(
  episodeId: number,
  speakerLabelMap: Record<string, string>,
): Promise<Episode> {
  return request<Episode>(`/api/episodes/${episodeId}/speaker-map`, {
    method: "PATCH",
    body: JSON.stringify({ speaker_label_map: speakerLabelMap }),
  });
}

export function downloadEpisodeAudio(episodeId: number): Promise<Job> {
  return request<Job>(`/api/episodes/${episodeId}/download`, {
    method: "POST",
  });
}

export function normalizeEpisodeAudio(episodeId: number): Promise<Job> {
  return request<Job>(`/api/episodes/${episodeId}/normalize`, {
    method: "POST",
  });
}

export function transcribeEpisodeAudio(episodeId: number): Promise<Job> {
  return request<Job>(`/api/episodes/${episodeId}/transcribe`, {
    method: "POST",
  });
}

export function diarizeEpisodeAudio(episodeId: number): Promise<Job> {
  return request<Job>(`/api/episodes/${episodeId}/diarize`, {
    method: "POST",
  });
}

export function generateEpisodeChunks(
  episodeId: number,
  options: { force?: boolean } = {},
): Promise<Job> {
  const params = new URLSearchParams();
  if (options.force) {
    params.set("force", "true");
  }
  const query = params.toString();
  return request<Job>(`/api/episodes/${episodeId}/chunks${query ? `?${query}` : ""}`, {
    method: "POST",
  });
}

export function generateEpisodeChunkTurns(
  episodeId: number,
): Promise<GenerateChunkTurnsResponse> {
  return request<GenerateChunkTurnsResponse>(
    `/api/episodes/${episodeId}/chunk-turns`,
    {
      method: "POST",
    },
  );
}
