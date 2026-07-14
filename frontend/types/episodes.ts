export type EpisodeSplit = "train" | "validation" | "test" | "exclude" | "unset";

export type Episode = {
  id: number;
  rss_feed_url: string;
  rss_guid: string | null;
  title: string;
  description: string | null;
  published_at: string | null;
  episode_url: string | null;
  enclosure_url: string;
  enclosure_type: string | null;
  enclosure_length: number | null;
  local_audio_path: string | null;
  normalized_audio_path: string | null;
  duration_seconds: number | null;
  status: string;
  split: EpisodeSplit;
  speaker_label_map: Record<string, string> | null;
  created_at: string;
  updated_at: string;
};

export type Job = {
  id: number;
  job_type: string;
  episode_id: number | null;
  status: string;
  progress: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
};

export type IngestResponse = {
  job: Job;
  summary: {
    feed_url: string;
    parsed: number;
    created: number;
    updated: number;
    skipped: number;
  };
  episodes: Episode[];
};

export type Segment = {
  id: number;
  episode_id: number;
  start_time: number;
  end_time: number;
  baseline_text: string;
  baseline_speaker: string;
  confidence: number | null;
  needs_review: boolean;
  provider: string;
  model_name: string;
  created_at: string;
  updated_at: string;
};

export type Transcript = {
  id: number;
  episode_id: number;
  source: string;
  provider: string | null;
  model_name: string | null;
  text: string;
  created_at: string;
  updated_at: string;
};

export type TranscribeResponse = {
  episode: Episode;
  transcript: Transcript;
  segments: Segment[];
};

export type SpeakerTurn = {
  id: number;
  episode_id: number;
  start_time: number;
  end_time: number;
  speaker_label: string;
  confidence: number | null;
  source: string;
  provider: string;
  model_name: string;
  created_at: string;
  updated_at: string;
};

export type DiarizeResponse = {
  episode: Episode;
  speaker_turns: SpeakerTurn[];
  segments: Segment[];
  rttm_path: string;
  updated_segments: number;
};

export type Chunk = {
  id: number;
  episode_id: number;
  start_time: number;
  end_time: number;
  audio_chunk_path: string | null;
  baseline_text: string;
  corrected_text: string | null;
  baseline_speaker: string;
  corrected_speaker: string | null;
  review_status: string;
  notes: string | null;
  turns: ChunkTurn[];
  created_at: string;
  updated_at: string;
};

export type ChunkTurn = {
  id: number;
  chunk_id: number;
  start_time: number;
  end_time: number;
  sort_order: number;
  baseline_text: string;
  corrected_text: string | null;
  baseline_speaker: string;
  corrected_speaker: string | null;
  review_status: string;
  notes: string | null;
  manual_split: boolean;
  split_source_turn_id: number | null;
  split_source_text: string | null;
  source_segment_id: number | null;
  source_speaker_turn_id: number | null;
  created_at: string;
  updated_at: string;
};

export type GenerateChunksResponse = {
  episode: Episode;
  chunks: Chunk[];
};

export type GenerateChunkTurnsResponse = GenerateChunksResponse & {
  created_turns: number;
};

export type ReviewStatus =
  | "unreviewed"
  | "reviewed"
  | "needs_followup"
  | "excluded";

export type ChunkUpdate = {
  corrected_text?: string | null;
  corrected_speaker?: string | null;
  review_status?: ReviewStatus;
  notes?: string | null;
  replace_turns?: boolean;
  turns?: ChunkTurnUpdate[];
};

export type ChunkTurnUpdate = {
  id?: number | null;
  start_time?: number;
  end_time?: number;
  sort_order?: number;
  baseline_text?: string;
  baseline_speaker?: string;
  corrected_text?: string | null;
  corrected_speaker?: string | null;
  review_status?: ReviewStatus;
  notes?: string | null;
  manual_split?: boolean | null;
  split_source_turn_id?: number | null;
  split_source_text?: string | null;
  source_segment_id?: number | null;
  source_speaker_turn_id?: number | null;
};

export type ExportSplitSummary = {
  split: "train" | "validation" | "test";
  count: number;
  duration_seconds: number;
  path: string;
};

export type ExportPreviewRecord = {
  id: string;
  episode_id: number;
  chunk_id: number;
  split: "train" | "validation" | "test";
  audio_path: string | null;
  start_time: number;
  end_time: number;
  duration_seconds: number;
  speaker: string;
  text: string;
  speaker_text: string;
  review_status: string;
  chunk_updated_at: string;
  speaker_turns: Array<{
    id: number;
    start_time: number;
    end_time: number;
    speaker: string;
    text: string;
    baseline_text: string;
    baseline_speaker: string;
    review_status: string;
    manual_split: boolean;
    split_source_turn_id: number | null;
    split_source_text: string | null;
  }>;
  episode: {
    title: string;
    rss_guid: string | null;
    published_at: string | null;
  };
};

export type DatasetExport = {
  export_id: string;
  generated_at: string;
  output_dir: string;
  total_count: number;
  total_duration_seconds: number;
  splits: ExportSplitSummary[];
  preview: ExportPreviewRecord[];
  manifest_path: string;
};

export type TrainingRequirement = {
  key: string;
  label: string;
  actual: number | string;
  required: number | string;
  met: boolean;
  unit: string | null;
};

export type TrainingSplitCount = {
  split: "train" | "validation" | "test";
  reviewed_chunks: number;
  reviewed_duration_seconds: number;
  training_ready_chunks: number;
  training_ready_duration_seconds: number;
};

export type TrainingReadiness = {
  ready: boolean;
  status: "ready" | "not_ready";
  reviewed_chunks: number;
  reviewed_duration_seconds: number;
  training_ready_chunks: number;
  training_ready_duration_seconds: number;
  split_counts: TrainingSplitCount[];
  requirements: TrainingRequirement[];
  blocking_reasons: string[];
  planned_run_type: string;
  planned_base_model: string;
};

export type UiConfig = {
  speaker_map_targets: string[];
};
