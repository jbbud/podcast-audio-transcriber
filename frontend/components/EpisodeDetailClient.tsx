"use client";

import {
  ArrowLeft,
  Captions,
  Check,
  Download,
  ExternalLink,
  GitBranch,
  RefreshCw,
  RotateCcw,
  Scissors,
  SkipForward,
  SlidersHorizontal,
  StepBack,
  StepForward,
  UserRound,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";

import { StatusBadge } from "@/components/StatusBadge";
import {
  diarizeEpisodeAudio,
  downloadEpisodeAudio,
  generateEpisodeChunkTurns,
  generateEpisodeChunks,
  getChunkAudioUrl,
  getEpisode,
  getJob,
  getUiConfig,
  listEpisodeChunks,
  listEpisodeSegments,
  listEpisodeSpeakerTurns,
  normalizeEpisodeAudio,
  transcribeEpisodeAudio,
  updateChunk,
  updateEpisodeSpeakerMap,
} from "@/lib/api";
import type {
  Chunk,
  ChunkTurn,
  ChunkUpdate,
  Episode,
  Job,
  ReviewStatus,
  Segment,
  SpeakerTurn,
} from "@/types/episodes";

const REVIEW_STATUSES: { value: ReviewStatus; label: string }[] = [
  { value: "unreviewed", label: "Unreviewed" },
  { value: "reviewed", label: "Reviewed" },
  { value: "needs_followup", label: "Needs follow-up" },
  { value: "excluded", label: "Excluded" },
];

const SPEAKER_CYCLE = ["SPEAKER_00", "SPEAKER_01", "Unknown"];
const DEFAULT_SPEAKER_MAP_TARGETS = ["Host A", "Host B", "Guest", "Unknown"];
const PLAYBACK_RATES = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];

type EpisodeTab = "original" | "updated" | "updater";

type EditableTurn = {
  id: number | null;
  startTime: number;
  endTime: number;
  sortOrder: number;
  baselineText: string;
  baselineSpeaker: string;
  correctedText: string | null;
  correctedSpeaker: string | null;
  reviewStatus: ReviewStatus;
  notes: string | null;
  manualSplit: boolean;
  splitSourceTurnId: number | null;
  splitSourceText: string | null;
  sourceSegmentId: number | null;
  sourceSpeakerTurnId: number | null;
};

export function EpisodeDetailClient({ episodeId }: { episodeId: number }) {
  const [episode, setEpisode] = useState<Episode | null>(null);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [speakerTurns, setSpeakerTurns] = useState<SpeakerTurn[]>([]);
  const [chunks, setChunks] = useState<Chunk[]>([]);
  const [speakerMapTargets, setSpeakerMapTargets] = useState(
    DEFAULT_SPEAKER_MAP_TARGETS,
  );
  const [chunksAvailable, setChunksAvailable] = useState(true);
  const [activeTab, setActiveTab] = useState<EpisodeTab>("updater");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [action, setAction] = useState<
    | "download"
    | "normalize"
    | "transcribe"
    | "diarize"
    | "chunk"
    | "split"
    | "speaker-map"
    | null
  >(null);

  async function loadEpisode() {
    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const episodeResult = await getEpisode(episodeId);
      setEpisode(episodeResult);

      const [segmentResult, speakerTurnResult, chunkResult] =
        await Promise.allSettled([
          listEpisodeSegments(episodeId),
          listEpisodeSpeakerTurns(episodeId),
          listEpisodeChunks(episodeId),
        ]);
      const uiConfigResult = await getUiConfig().catch(() => null);

      setSegments(segmentResult.status === "fulfilled" ? segmentResult.value : []);
      setSpeakerTurns(
        speakerTurnResult.status === "fulfilled" ? speakerTurnResult.value : [],
      );
      setSpeakerMapTargets(
        uiConfigResult?.speaker_map_targets.length
          ? uiConfigResult.speaker_map_targets
          : DEFAULT_SPEAKER_MAP_TARGETS,
      );

      if (chunkResult.status === "fulfilled") {
        setChunksAvailable(true);
        setChunks(chunkResult.value);
      } else {
        setChunksAvailable(false);
        setChunks([]);
        setMessage(
          "Chunks are saved, but the running backend has not loaded the chunks endpoint yet. Restart the backend.",
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load episode");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadEpisode();
  }, [episodeId]);

  async function handleDownload() {
    await runEpisodeJob("download", () => downloadEpisodeAudio(episodeId), "Audio downloaded");
  }

  async function handleNormalize() {
    await runEpisodeJob("normalize", () => normalizeEpisodeAudio(episodeId), "Audio normalized");
  }

  async function handleTranscribe() {
    await runEpisodeJob("transcribe", () => transcribeEpisodeAudio(episodeId), "Transcript saved");
  }

  async function handleDiarize() {
    await runEpisodeJob("diarize", () => diarizeEpisodeAudio(episodeId), "Diarization saved");
  }

  async function handleChunk() {
    await runEpisodeJob("chunk", () => generateEpisodeChunks(episodeId), "Review chunks generated");
  }

  async function runEpisodeJob(
    actionName: Exclude<typeof action, "split" | "speaker-map" | null>,
    startJob: () => Promise<Job>,
    successMessage: string,
  ) {
    setAction(actionName);
    setError(null);
    setMessage(null);
    try {
      const job = await startJob();
      await waitForEpisodeJob(job, successMessage);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Episode action failed");
    } finally {
      setAction(null);
    }
  }

  async function handleChunkTurns() {
    setAction("split");
    setError(null);
    setMessage(null);
    try {
      const response = await generateEpisodeChunkTurns(episodeId);
      setEpisode(response.episode);
      setChunks(response.chunks);
      setMessage(`Created ${response.created_turns} chunk split rows`);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Chunk split generation failed",
      );
    } finally {
      setAction(null);
    }
  }

  async function handleChunkUpdate(
    chunkId: number,
    payload: ChunkUpdate,
  ): Promise<Chunk> {
    const updated = await updateChunk(chunkId, payload);
    setChunks((current) =>
      current.map((chunk) => (chunk.id === updated.id ? updated : chunk)),
    );
    return updated;
  }

  async function handleSpeakerMapSave(speakerLabelMap: Record<string, string>) {
    setAction("speaker-map");
    setError(null);
    setMessage(null);
    try {
      const updated = await updateEpisodeSpeakerMap(episodeId, speakerLabelMap);
      setEpisode(updated);
      setMessage("Speaker map saved");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Speaker map save failed");
    } finally {
      setAction(null);
    }
  }

  async function waitForEpisodeJob(initialJob: Job, successMessage: string) {
    let job = initialJob;
    setMessage(jobMessage(job));
    while (job.status === "queued" || job.status === "running") {
      await delay(2000);
      job = await getJob(job.id);
      setMessage(jobMessage(job));
    }

    if (job.status === "failed") {
      throw new Error(job.error_message ?? "Job failed");
    }

    await loadEpisode();
    setMessage(successMessage);
  }

  if (loading) {
    return (
      <div className="panel empty-state">
        <RefreshCw size={22} aria-hidden="true" />
      </div>
    );
  }

  if (error || episode === null) {
    return <div className="panel notice error">{error ?? "Episode not found"}</div>;
  }

  const speakerMap = episode.speaker_label_map ?? {};
  const mapSpeaker = (speaker: string | null | undefined) =>
    resolveSpeakerLabel(speaker, speakerMap);
  const speakerLabels = buildSpeakerMapLabels(chunks, segments, speakerTurns);
  const reviewedChunks = chunks.filter(
    (chunk) => chunk.review_status === "reviewed",
  ).length;

  return (
    <>
      <div className="page-heading">
        <div>
          <Link className="button secondary" href="/episodes">
            <ArrowLeft size={16} aria-hidden="true" />
            Episodes
          </Link>
          <h1 className="page-title">{episode.title}</h1>
          <p className="page-subtitle">{formatDateTime(episode.published_at)}</p>
        </div>
        <StatusBadge status={episode.status} />
      </div>

      <div className="detail-grid">
        <Detail label="Split" value={episode.split} />
        <Detail label="RSS guid" value={episode.rss_guid ?? "None"} />
        <Detail
          label="Duration"
          value={
            episode.duration_seconds
              ? formatDuration(episode.duration_seconds)
              : "Unknown"
          }
        />
        <Detail label="Enclosure type" value={episode.enclosure_type ?? "Unknown"} />
        <Detail
          label="Enclosure length"
          value={episode.enclosure_length?.toLocaleString() ?? "Unknown"}
        />
        <Detail label="Raw audio" value={episode.local_audio_path ?? "Not downloaded"} />
        <Detail
          label="Normalized audio"
          value={episode.normalized_audio_path ?? "Not normalized"}
        />
      </div>

      <section className="panel action-panel">
        <div className="ingest-bar">
          <button
            className="button"
            type="button"
            onClick={handleDownload}
            disabled={action !== null}
            title="Download audio"
          >
            <Download size={16} aria-hidden="true" />
            {action === "download" ? "Downloading" : "Download"}
          </button>
          <button
            className="button secondary"
            type="button"
            onClick={handleNormalize}
            disabled={action !== null || !episode.local_audio_path}
            title="Normalize audio"
          >
            <SlidersHorizontal size={16} aria-hidden="true" />
            {action === "normalize" ? "Normalizing" : "Normalize"}
          </button>
          <button
            className="button secondary"
            type="button"
            onClick={handleTranscribe}
            disabled={action !== null || !episode.normalized_audio_path}
            title="Transcribe audio"
          >
            <Captions size={16} aria-hidden="true" />
            {action === "transcribe" ? "Transcribing" : "Transcribe"}
          </button>
          <button
            className="button secondary"
            type="button"
            onClick={handleDiarize}
            disabled={action !== null || !episode.normalized_audio_path}
            title="Diarize speakers"
          >
            <UserRound size={16} aria-hidden="true" />
            {action === "diarize" ? "Diarizing" : "Diarize"}
          </button>
          <button
            className="button secondary"
            type="button"
            onClick={handleChunk}
            disabled={
              action !== null ||
              !chunksAvailable ||
              !episode.normalized_audio_path ||
              segments.length === 0
            }
            title="Generate chunks"
          >
            <Scissors size={16} aria-hidden="true" />
            {action === "chunk" ? "Chunking" : "Chunks"}
          </button>
          <button
            className="button secondary"
            type="button"
            onClick={handleChunkTurns}
            disabled={action !== null || !chunksAvailable || chunks.length === 0}
            title="Generate chunk split rows"
          >
            <GitBranch size={16} aria-hidden="true" />
            {action === "split" ? "Splitting" : "Splits"}
          </button>
          <a
            className="button secondary"
            href={episode.enclosure_url}
            target="_blank"
            rel="noreferrer"
          >
            <ExternalLink size={16} aria-hidden="true" />
            Enclosure
          </a>
        </div>
        {message ? <div className="notice">{message}</div> : null}
        {error ? <div className="notice error">{error}</div> : null}
      </section>

      <section className="panel transcript-tabs-panel">
        <div className="episode-tabs" role="tablist" aria-label="Transcript views">
          <TabButton
            active={activeTab === "original"}
            label="Original transcript"
            onClick={() => setActiveTab("original")}
          />
          <TabButton
            active={activeTab === "updated"}
            label="Updated transcript"
            onClick={() => setActiveTab("updated")}
          />
          <TabButton
            active={activeTab === "updater"}
            label="Transcript updater"
            onClick={() => setActiveTab("updater")}
          />
        </div>

        {activeTab === "original" ? (
          <OriginalTranscriptTab
            segments={segments}
            speakerTurns={speakerTurns}
            mapSpeaker={mapSpeaker}
          />
        ) : null}
        {activeTab === "updated" ? (
          <UpdatedTranscriptTab chunks={chunks} mapSpeaker={mapSpeaker} />
        ) : null}
        {activeTab === "updater" ? (
          <TranscriptUpdater
            chunks={chunks}
            speakerLabels={speakerLabels}
            speakerMap={speakerMap}
            speakerMapTargets={speakerMapTargets}
            savingSpeakerMap={action === "speaker-map"}
            reviewedChunks={reviewedChunks}
            mapSpeaker={mapSpeaker}
            onSaveSpeakerMap={handleSpeakerMapSave}
            onSaveChunk={handleChunkUpdate}
          />
        ) : null}
      </section>
    </>
  );
}

function TabButton({
  active,
  label,
  onClick,
}: {
  active: boolean;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      aria-selected={active}
      className={active ? "active" : undefined}
      onClick={onClick}
      role="tab"
      type="button"
    >
      {label}
    </button>
  );
}

function OriginalTranscriptTab({
  segments,
  speakerTurns,
  mapSpeaker,
}: {
  segments: Segment[];
  speakerTurns: SpeakerTurn[];
  mapSpeaker: (speaker: string | null | undefined) => string;
}) {
  return (
    <div className="tab-body">
      <div className="transcript-heading">
        <h2>Original Transcript</h2>
        <span>
          {segments.length} segments / {speakerTurns.length} speaker turns
        </span>
      </div>
      {segments.length > 0 ? (
        <ol className="transcript-list">
          {segments.map((segment) => (
            <li key={segment.id} className="transcript-row">
              <div className="segment-time">
                {formatTimestamp(segment.start_time)} -{" "}
                {formatTimestamp(segment.end_time)}
              </div>
              <div className="transcript-line">
                <span>{mapSpeaker(segment.baseline_speaker)}</span>
                <p>{segment.baseline_text}</p>
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <div className="empty-state">No baseline transcript yet</div>
      )}
    </div>
  );
}

function UpdatedTranscriptTab({
  chunks,
  mapSpeaker,
}: {
  chunks: Chunk[];
  mapSpeaker: (speaker: string | null | undefined) => string;
}) {
  const rows = chunks.flatMap((chunk) => transcriptRowsForChunk(chunk, mapSpeaker));
  return (
    <div className="tab-body">
      <div className="transcript-heading">
        <h2>Updated Transcript</h2>
        <span>{rows.length} sections</span>
      </div>
      {rows.length > 0 ? (
        <ol className="transcript-list">
          {rows.map((row) => (
            <li key={row.id} className="transcript-row">
              <div className="segment-time">
                {formatTimestamp(row.startTime)} - {formatTimestamp(row.endTime)}
              </div>
              <div className="transcript-line">
                <span>{row.speaker}</span>
                <p>{row.text}</p>
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <div className="empty-state">No updated chunks yet</div>
      )}
    </div>
  );
}

function TranscriptUpdater({
  chunks,
  speakerLabels,
  speakerMap,
  speakerMapTargets,
  savingSpeakerMap,
  reviewedChunks,
  mapSpeaker,
  onSaveSpeakerMap,
  onSaveChunk,
}: {
  chunks: Chunk[];
  speakerLabels: string[];
  speakerMap: Record<string, string>;
  speakerMapTargets: string[];
  savingSpeakerMap: boolean;
  reviewedChunks: number;
  mapSpeaker: (speaker: string | null | undefined) => string;
  onSaveSpeakerMap: (speakerLabelMap: Record<string, string>) => Promise<void>;
  onSaveChunk: (chunkId: number, payload: ChunkUpdate) => Promise<Chunk>;
}) {
  const [activeChunkIndex, setActiveChunkIndex] = useState(0);
  const [activeTurnIndex, setActiveTurnIndex] = useState(0);
  const [draftText, setDraftText] = useState("");
  const [draftSpeaker, setDraftSpeaker] = useState("Unknown");
  const [draftStatus, setDraftStatus] = useState<ReviewStatus>("unreviewed");
  const [draftNotes, setDraftNotes] = useState("");
  const [chunkStatus, setChunkStatus] = useState<ReviewStatus>("unreviewed");
  const [chunkNotes, setChunkNotes] = useState("");
  const [selectionStart, setSelectionStart] = useState(0);
  const [selectionEnd, setSelectionEnd] = useState(0);
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [playbackRate, setPlaybackRate] = useState(1);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const activeChunk = chunks[activeChunkIndex] ?? null;
  const activeTurns = useMemo(
    () => sortedTurns(activeChunk?.turns ?? []),
    [activeChunk],
  );
  const hasTurnSplits = activeTurns.length > 0;
  const activeTurn = hasTurnSplits ? activeTurns[activeTurnIndex] ?? null : null;
  const sectionStart = activeTurn?.start_time ?? activeChunk?.start_time ?? 0;
  const sectionEnd = activeTurn?.end_time ?? activeChunk?.end_time ?? 0;
  const previousChunk = chunks[activeChunkIndex - 1] ?? null;
  const nextChunk = chunks[activeChunkIndex + 1] ?? null;

  useEffect(() => {
    if (activeChunkIndex >= chunks.length) {
      setActiveChunkIndex(Math.max(0, chunks.length - 1));
      setActiveTurnIndex(0);
    }
  }, [activeChunkIndex, chunks.length]);

  useEffect(() => {
    if (activeTurnIndex >= activeTurns.length) {
      setActiveTurnIndex(0);
    }
  }, [activeTurnIndex, activeTurns.length]);

  useEffect(() => {
    if (!activeChunk) {
      return;
    }

    if (activeTurn) {
      setDraftText(activeTurn.corrected_text ?? activeTurn.baseline_text);
      setDraftSpeaker(activeTurn.corrected_speaker ?? activeTurn.baseline_speaker);
      setDraftStatus(normalizeReviewStatus(activeTurn.review_status));
      setDraftNotes(activeTurn.notes ?? "");
    } else {
      setDraftText(activeChunk.corrected_text ?? activeChunk.baseline_text);
      setDraftSpeaker(activeChunk.corrected_speaker ?? activeChunk.baseline_speaker);
      setDraftStatus(normalizeReviewStatus(activeChunk.review_status));
      setDraftNotes(activeChunk.notes ?? "");
    }

    setChunkStatus(normalizeReviewStatus(activeChunk.review_status));
    setChunkNotes(activeChunk.notes ?? "");
    setSelectionStart(0);
    setSelectionEnd(0);
    setSaveMessage(null);
    setSaveError(null);
  }, [activeChunk?.id, activeChunk?.updated_at, activeTurn?.id, activeTurnIndex]);

  useEffect(() => {
    textareaRef.current?.focus();
  }, [activeChunkIndex, activeTurnIndex]);

  function goNextSection() {
    if (hasTurnSplits && activeTurnIndex < activeTurns.length - 1) {
      setActiveTurnIndex((current) => current + 1);
      return;
    }
    if (activeChunkIndex < chunks.length - 1) {
      setActiveChunkIndex((current) => current + 1);
      setActiveTurnIndex(0);
    }
  }

  function goPreviousSection() {
    if (hasTurnSplits && activeTurnIndex > 0) {
      setActiveTurnIndex((current) => current - 1);
      return;
    }
    if (activeChunkIndex > 0) {
      const previous = chunks[activeChunkIndex - 1];
      setActiveChunkIndex((current) => current - 1);
      setActiveTurnIndex(Math.max(0, sortedTurns(previous.turns ?? []).length - 1));
    }
  }

  function handleReplay() {
    if (!audioRef.current) {
      return;
    }
    audioRef.current.currentTime = 0;
    void audioRef.current.play();
  }

  function restartSectionPlayback() {
    if (!audioRef.current || !activeChunk) {
      return;
    }
    audioRef.current.currentTime = Math.max(0, sectionStart - activeChunk.start_time);
    void audioRef.current.play();
  }

  function togglePlayback() {
    if (audioRef.current?.paused) {
      void audioRef.current.play();
    } else {
      audioRef.current?.pause();
    }
  }

  function setPlaybackRateAndAudio(nextRate: number) {
    setPlaybackRate(nextRate);
    if (audioRef.current) {
      audioRef.current.playbackRate = nextRate;
    }
  }

  function changePlaybackRate(direction: -1 | 1) {
    const currentIndex = PLAYBACK_RATES.indexOf(playbackRate);
    const safeIndex = currentIndex === -1 ? PLAYBACK_RATES.indexOf(1) : currentIndex;
    const nextIndex = Math.min(
      PLAYBACK_RATES.length - 1,
      Math.max(0, safeIndex + direction),
    );
    setPlaybackRateAndAudio(PLAYBACK_RATES[nextIndex]);
  }

  function cycleSpeaker() {
    const currentIndex = SPEAKER_CYCLE.indexOf(draftSpeaker);
    const nextIndex = currentIndex === -1 ? 0 : (currentIndex + 1) % SPEAKER_CYCLE.length;
    setDraftSpeaker(SPEAKER_CYCLE[nextIndex]);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.shiftKey && event.key === "Backspace") {
      event.preventDefault();
      restartSectionPlayback();
      return;
    }
    if (event.shiftKey && event.code === "Space") {
      event.preventDefault();
      togglePlayback();
      return;
    }
    if (event.shiftKey && event.key === "Enter") {
      event.preventDefault();
      void saveCurrentSection({ markReviewed: true, advance: true });
      return;
    }
    if (event.shiftKey && event.key === "ArrowLeft") {
      event.preventDefault();
      changePlaybackRate(-1);
      return;
    }
    if (event.shiftKey && event.key === "ArrowRight") {
      event.preventDefault();
      changePlaybackRate(1);
      return;
    }
    if (event.key === "Tab" && event.shiftKey) {
      event.preventDefault();
      cycleSpeaker();
      return;
    }
    if (event.key === "Tab") {
      event.preventDefault();
      goNextSection();
    }
  }

  async function saveCurrentSection({
    markReviewed = false,
    advance = false,
  }: {
    markReviewed?: boolean;
    advance?: boolean;
  } = {}) {
    if (!activeChunk) {
      return;
    }

    setSaving(true);
    setSaveMessage(null);
    setSaveError(null);
    try {
      const sectionStatus = markReviewed ? "reviewed" : draftStatus;
      const lastTurnInChunk = !hasTurnSplits || activeTurnIndex === activeTurns.length - 1;
      const shouldReviewChunk = markReviewed && lastTurnInChunk;
      const nextChunkStatus = shouldReviewChunk ? "reviewed" : chunkStatus;
      const payload = buildChunkUpdatePayload({
        chunk: activeChunk,
        activeTurn,
        activeTurns,
        draftText,
        draftSpeaker,
        draftStatus: sectionStatus,
        draftNotes,
        chunkStatus: nextChunkStatus,
        chunkNotes,
      });
      const updated = await onSaveChunk(activeChunk.id, payload);
      setChunkStatus(normalizeReviewStatus(updated.review_status));
      setSaveMessage("Saved");
      if (advance) {
        goNextSection();
      }
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  function handleSplitCurrentTurn() {
    if (!activeTurn || !activeChunk) {
      return;
    }

    const pieces =
      selectionStart === selectionEnd
        ? [
            trimPiece(draftText, 0, selectionStart),
            trimPiece(draftText, selectionStart, draftText.length),
          ]
        : [
            trimPiece(draftText, 0, selectionStart),
            trimPiece(draftText, selectionStart, selectionEnd),
            trimPiece(draftText, selectionEnd, draftText.length),
          ];
    const usablePieces = pieces.filter((piece) => piece.text.length > 0);
    if (usablePieces.length < 2) {
      setSaveMessage(null);
      setSaveError("Select text or place the cursor inside the turn before splitting");
      return;
    }

    const replacementTurns = activeTurns.flatMap((turn) => {
      if (turn.id !== activeTurn.id) {
        return [toEditableTurn(turn)];
      }
      return usablePieces.map((piece, index) =>
        buildSplitTurn(toEditableTurn(turn), piece, index, draftSpeaker),
      );
    });

    void saveReplacementTurns(activeChunk, replacementTurns);
  }

  async function saveReplacementTurns(chunk: Chunk, replacementTurns: EditableTurn[]) {
    setSaving(true);
    setSaveError(null);
    setSaveMessage(null);
    try {
      const updated = await onSaveChunk(chunk.id, {
        replace_turns: true,
        review_status: chunkStatus,
        notes: chunkNotes,
        turns: replacementTurns.map(turnToPayload),
      });
      const updatedTurns = sortedTurns(updated.turns ?? []);
      const nextIndex = Math.min(activeTurnIndex, Math.max(0, updatedTurns.length - 1));
      setActiveTurnIndex(nextIndex);
      setSaveMessage("Saved");
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Split failed");
    } finally {
      setSaving(false);
    }
  }

  if (!activeChunk) {
    return (
      <div className="tab-body">
        <SpeakerMapEditor
          labels={speakerLabels}
          speakerMap={speakerMap}
          speakerMapTargets={speakerMapTargets}
          saving={savingSpeakerMap}
          onSave={onSaveSpeakerMap}
        />
        <div className="empty-state">No review chunks yet</div>
      </div>
    );
  }

  const activeSpeaker = mapSpeaker(draftSpeaker);
  const sectionCount = chunks.reduce(
    (count, chunk) => count + Math.max(1, chunk.turns?.length ?? 0),
    0,
  );
  const sectionNumber = sectionOrdinal(chunks, activeChunkIndex, activeTurnIndex);
  const canSplit = Boolean(activeTurn);

  return (
    <div className="tab-body">
      <SpeakerMapEditor
        labels={speakerLabels}
        speakerMap={speakerMap}
        speakerMapTargets={speakerMapTargets}
        saving={savingSpeakerMap}
        onSave={onSaveSpeakerMap}
      />

      <div className="updater-shell" onKeyDown={handleKeyDown}>
        <aside className="updater-rail">
          <div className="updater-stat">
            <span>Reviewed</span>
            <strong>
              {reviewedChunks}/{chunks.length}
            </strong>
          </div>
          <div className="updater-stat">
            <span>Section</span>
            <strong>
              {sectionNumber}/{sectionCount}
            </strong>
          </div>
          <div className="updater-stat">
            <span>Speed</span>
            <strong>{playbackRate}x</strong>
          </div>
          <ol className="chunk-index-list">
            {chunks.map((chunk, index) => (
              <li key={chunk.id}>
                <button
                  className={index === activeChunkIndex ? "active" : undefined}
                  type="button"
                  onClick={() => {
                    setActiveChunkIndex(index);
                    setActiveTurnIndex(0);
                  }}
                >
                  <span>{index + 1}</span>
                  <StatusDot status={chunk.review_status} />
                </button>
              </li>
            ))}
          </ol>
        </aside>

        <div className="updater-main">
          <div className="updater-toolbar">
            <button
              className="button secondary icon-button"
              type="button"
              onClick={goPreviousSection}
              disabled={activeChunkIndex === 0 && activeTurnIndex === 0}
              title="Previous section"
            >
              <StepBack size={16} aria-hidden="true" />
            </button>
            <button
              className="button secondary icon-button"
              type="button"
              onClick={goNextSection}
              disabled={
                activeChunkIndex === chunks.length - 1 &&
                (!hasTurnSplits || activeTurnIndex === activeTurns.length - 1)
              }
              title="Next section"
            >
              <StepForward size={16} aria-hidden="true" />
            </button>
            <button
              className="button secondary icon-button"
              type="button"
              onClick={handleReplay}
              title="Replay chunk"
            >
              <RotateCcw size={16} aria-hidden="true" />
            </button>
            <button
              className="button secondary"
              type="button"
              onClick={() => changePlaybackRate(-1)}
              title="Decrease speed"
            >
              {PLAYBACK_RATES[Math.max(0, PLAYBACK_RATES.indexOf(playbackRate) - 1)]}x
            </button>
            <button
              className="button secondary"
              type="button"
              onClick={() => changePlaybackRate(1)}
              title="Increase speed"
            >
              {PLAYBACK_RATES[
                Math.min(
                  PLAYBACK_RATES.length - 1,
                  PLAYBACK_RATES.indexOf(playbackRate) + 1,
                )
              ]}
              x
            </button>
          </div>

          <div className="updater-card">
            <div className="chunk-meta">
              <span>
                {formatTimestamp(sectionStart)} - {formatTimestamp(sectionEnd)}
              </span>
              <span>{activeSpeaker}</span>
              <span>{draftStatus}</span>
              {hasTurnSplits ? (
                <span>
                  {activeTurnIndex + 1}/{activeTurns.length}
                </span>
              ) : null}
            </div>

            {activeChunk.audio_chunk_path ? (
              <div className="chunk-audio-block">
                <audio
                  ref={audioRef}
                  className="chunk-audio"
                  controls
                  preload="none"
                  src={getChunkAudioUrl(activeChunk.id)}
                  onLoadedMetadata={(event) => {
                    event.currentTarget.playbackRate = playbackRate;
                  }}
                />
              </div>
            ) : null}

            <div className="chunk-context">
              {previousChunk ? (
                <ContextSnippet
                  label="Previous"
                  chunk={previousChunk}
                  mapSpeaker={mapSpeaker}
                />
              ) : null}
              {nextChunk ? (
                <ContextSnippet
                  label="Next"
                  chunk={nextChunk}
                  mapSpeaker={mapSpeaker}
                />
              ) : null}
            </div>

            <textarea
              ref={textareaRef}
              className="chunk-textarea updater-textarea"
              value={draftText}
              onChange={(event) => setDraftText(event.target.value)}
              onSelect={(event) => {
                setSelectionStart(event.currentTarget.selectionStart);
                setSelectionEnd(event.currentTarget.selectionEnd);
              }}
              rows={7}
              aria-label="Corrected transcript section"
            />

            <div className="chunk-controls updater-controls">
              <label className="chunk-field">
                <span>Speaker</span>
                <select
                  className="input"
                  value={draftSpeaker}
                  onChange={(event) => setDraftSpeaker(event.target.value)}
                >
                  {SPEAKER_CYCLE.map((speaker) => (
                    <option key={speaker} value={speaker}>
                      {speakerOptionLabel(speaker, speakerMap)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="chunk-field">
                <span>Status</span>
                <select
                  className="input"
                  value={draftStatus}
                  onChange={(event) =>
                    setDraftStatus(event.target.value as ReviewStatus)
                  }
                >
                  {REVIEW_STATUSES.map((status) => (
                    <option key={status.value} value={status.value}>
                      {status.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="chunk-field">
                <span>Chunk Status</span>
                <select
                  className="input"
                  value={chunkStatus}
                  onChange={(event) =>
                    setChunkStatus(event.target.value as ReviewStatus)
                  }
                >
                  {REVIEW_STATUSES.map((status) => (
                    <option key={status.value} value={status.value}>
                      {status.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <label className="chunk-field">
              <span>Notes</span>
              <textarea
                className="chunk-notes"
                value={draftNotes}
                onChange={(event) => setDraftNotes(event.target.value)}
                rows={2}
              />
            </label>
            <label className="chunk-field">
              <span>Chunk Notes</span>
              <textarea
                className="chunk-notes"
                value={chunkNotes}
                onChange={(event) => setChunkNotes(event.target.value)}
                rows={2}
              />
            </label>

            <details className="baseline-details">
              <summary>Baseline</summary>
              <p>{activeTurn?.baseline_text ?? activeChunk.baseline_text}</p>
            </details>

            <div className="chunk-save-row">
              <button
                className="button"
                type="button"
                onClick={() => void saveCurrentSection()}
                disabled={saving}
              >
                {saving ? "Saving" : "Save"}
              </button>
              <button
                className="button secondary"
                type="button"
                onClick={() =>
                  void saveCurrentSection({ markReviewed: true, advance: true })
                }
                disabled={saving}
                title="Mark reviewed and advance"
              >
                <Check size={16} aria-hidden="true" />
                Reviewed
              </button>
              <button
                className="button secondary"
                type="button"
                onClick={goNextSection}
                title="Skip to next section"
              >
                <SkipForward size={16} aria-hidden="true" />
                Skip
              </button>
              {canSplit ? (
                <button
                  className="button secondary"
                  type="button"
                  onClick={handleSplitCurrentTurn}
                  disabled={saving}
                  title="Split current turn"
                >
                  <Scissors size={16} aria-hidden="true" />
                  Split
                </button>
              ) : null}
              {saveMessage ? <span className="save-message">{saveMessage}</span> : null}
              {saveError ? <span className="save-error">{saveError}</span> : null}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function SpeakerMapEditor({
  labels,
  speakerMap,
  speakerMapTargets,
  saving,
  onSave,
}: {
  labels: string[];
  speakerMap: Record<string, string>;
  speakerMapTargets: string[];
  saving: boolean;
  onSave: (speakerLabelMap: Record<string, string>) => Promise<void>;
}) {
  const defaultDraftMap = useMemo(
    () => buildDefaultSpeakerMap(labels, speakerMap, speakerMapTargets),
    [labels, speakerMap, speakerMapTargets],
  );
  const draftMapSignature = JSON.stringify(defaultDraftMap);
  const [draftMap, setDraftMap] = useState<Record<string, string>>(defaultDraftMap);

  useEffect(() => {
    setDraftMap(defaultDraftMap);
  }, [draftMapSignature]);

  function updateLabel(sourceLabel: string, speakerName: string) {
    setDraftMap((current) => ({
      ...current,
      [sourceLabel]: speakerName,
    }));
  }

  async function handleSave() {
    const nextMap = Object.fromEntries(
      labels.map((label) => [label, draftMap[label] || defaultDraftMap[label] || label]),
    );
    await onSave(nextMap);
  }

  return (
    <div className="speaker-map-inline">
      <div className="speaker-map-header">
        <h2>Speaker Map</h2>
        <span>{labels.length} labels</span>
      </div>
      <div className="speaker-map-list compact">
        {labels.map((label) => (
          <label className="speaker-map-row" key={label}>
            <span>{label}</span>
            <select
              className="input"
              value={draftMap[label] || defaultDraftMap[label] || label}
              onChange={(event) => updateLabel(label, event.target.value)}
            >
              {[draftMap[label], defaultDraftMap[label], ...speakerMapTargets, label]
                .filter((value): value is string => Boolean(value))
                .filter((value, index, options) => options.indexOf(value) === index)
                .map((speaker) => (
                  <option key={speaker} value={speaker}>
                    {speaker}
                  </option>
                ))}
            </select>
          </label>
        ))}
        <button
          className="button secondary"
          type="button"
          onClick={handleSave}
          disabled={saving}
        >
          {saving ? "Saving" : "Save Map"}
        </button>
      </div>
    </div>
  );
}

function buildChunkUpdatePayload({
  chunk,
  activeTurn,
  activeTurns,
  draftText,
  draftSpeaker,
  draftStatus,
  draftNotes,
  chunkStatus,
  chunkNotes,
}: {
  chunk: Chunk;
  activeTurn: ChunkTurn | null;
  activeTurns: ChunkTurn[];
  draftText: string;
  draftSpeaker: string;
  draftStatus: ReviewStatus;
  draftNotes: string;
  chunkStatus: ReviewStatus;
  chunkNotes: string;
}): ChunkUpdate {
  if (!activeTurn) {
    return {
      corrected_text: draftText,
      corrected_speaker: draftSpeaker,
      review_status: draftStatus,
      notes: draftNotes,
    };
  }

  return {
    replace_turns: true,
    review_status: chunkStatus,
    notes: chunkNotes,
    turns: activeTurns.map((turn, index) =>
      turn.id === activeTurn.id
        ? {
            ...turnToPayload(toEditableTurn(turn)),
            sort_order: index + 1,
            corrected_text: draftText,
            corrected_speaker: draftSpeaker,
            review_status: draftStatus,
            notes: draftNotes,
          }
        : {
            ...turnToPayload(toEditableTurn(turn)),
            sort_order: index + 1,
          },
    ),
  };
}

function toEditableTurn(turn: ChunkTurn): EditableTurn {
  return {
    id: turn.id,
    startTime: turn.start_time,
    endTime: turn.end_time,
    sortOrder: turn.sort_order,
    baselineText: turn.baseline_text,
    baselineSpeaker: turn.baseline_speaker,
    correctedText: turn.corrected_text,
    correctedSpeaker: turn.corrected_speaker,
    reviewStatus: normalizeReviewStatus(turn.review_status),
    notes: turn.notes,
    manualSplit: turn.manual_split,
    splitSourceTurnId: turn.split_source_turn_id,
    splitSourceText: turn.split_source_text,
    sourceSegmentId: turn.source_segment_id,
    sourceSpeakerTurnId: turn.source_speaker_turn_id,
  };
}

function turnToPayload(turn: EditableTurn) {
  return {
    id: turn.id,
    start_time: turn.startTime,
    end_time: turn.endTime,
    sort_order: turn.sortOrder,
    baseline_text: turn.baselineText,
    baseline_speaker: turn.baselineSpeaker,
    corrected_text: turn.correctedText,
    corrected_speaker: turn.correctedSpeaker,
    review_status: turn.reviewStatus,
    notes: turn.notes,
    manual_split: turn.manualSplit,
    split_source_turn_id: turn.splitSourceTurnId,
    split_source_text: turn.splitSourceText,
    source_segment_id: turn.sourceSegmentId,
    source_speaker_turn_id: turn.sourceSpeakerTurnId,
  };
}

function ContextSnippet({
  label,
  chunk,
  mapSpeaker,
}: {
  label: "Previous" | "Next";
  chunk: Chunk;
  mapSpeaker: (speaker: string | null | undefined) => string;
}) {
  const rows = transcriptRowsForChunk(chunk, mapSpeaker);
  const text = rows.map((row) => `${row.speaker}: ${row.text}`).join(" ");
  return (
    <div className="context-snippet">
      <span>
        {label} / {formatTimestamp(chunk.start_time)} -{" "}
        {formatTimestamp(chunk.end_time)}
      </span>
      <p>{truncateText(text, 180)}</p>
    </div>
  );
}

function StatusDot({ status }: { status: string }) {
  return <span className={`status-dot ${status}`} aria-hidden="true" />;
}

type TranscriptRow = {
  id: string;
  startTime: number;
  endTime: number;
  speaker: string;
  text: string;
};

function transcriptRowsForChunk(
  chunk: Chunk,
  mapSpeaker: (speaker: string | null | undefined) => string,
): TranscriptRow[] {
  const turns = sortedTurns(chunk.turns ?? []);
  if (turns.length > 0) {
    return turns.map((turn) => ({
      id: `turn-${turn.id}`,
      startTime: turn.start_time,
      endTime: turn.end_time,
      speaker: mapSpeaker(turn.corrected_speaker ?? turn.baseline_speaker),
      text: turn.corrected_text ?? turn.baseline_text,
    }));
  }

  return [
    {
      id: `chunk-${chunk.id}`,
      startTime: chunk.start_time,
      endTime: chunk.end_time,
      speaker: mapSpeaker(chunk.corrected_speaker ?? chunk.baseline_speaker),
      text: chunk.corrected_text ?? chunk.baseline_text,
    },
  ];
}

type TextPiece = {
  text: string;
  startOffset: number;
  endOffset: number;
  sourceLength: number;
};

function trimPiece(text: string, startOffset: number, endOffset: number): TextPiece {
  const raw = text.slice(startOffset, endOffset);
  const withoutLeading = raw.trimStart();
  const leadingTrimmed = raw.length - withoutLeading.length;
  const trimmed = withoutLeading.trimEnd();
  const trailingTrimmed = withoutLeading.length - trimmed.length;

  return {
    text: trimmed,
    startOffset: startOffset + leadingTrimmed,
    endOffset: endOffset - trailingTrimmed,
    sourceLength: text.length,
  };
}

function buildSplitTurn(
  sourceTurn: EditableTurn,
  piece: TextPiece,
  index: number,
  speaker: string,
): EditableTurn {
  return {
    id: null,
    startTime: timeAtTextOffset(sourceTurn, piece.startOffset, piece.sourceLength),
    endTime: timeAtTextOffset(sourceTurn, piece.endOffset, piece.sourceLength),
    sortOrder: sourceTurn.sortOrder + index + 1,
    baselineText: piece.text,
    baselineSpeaker: speaker,
    correctedText: piece.text,
    correctedSpeaker: speaker,
    reviewStatus: sourceTurn.reviewStatus,
    notes: index === 0 ? sourceTurn.notes : null,
    manualSplit: true,
    splitSourceTurnId: sourceTurn.id,
    splitSourceText: sourceTurn.splitSourceText ?? sourceTurn.baselineText,
    sourceSegmentId: sourceTurn.sourceSegmentId,
    sourceSpeakerTurnId: sourceTurn.sourceSpeakerTurnId,
  };
}

function timeAtTextOffset(
  turn: EditableTurn,
  offset: number,
  sourceLength: number,
) {
  const ratio = sourceLength > 0 ? offset / sourceLength : 0;
  return turn.startTime + (turn.endTime - turn.startTime) * ratio;
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div className="detail-item">
      <div className="detail-label">{label}</div>
      <div className="detail-value">{value}</div>
    </div>
  );
}

function formatDateTime(value: string | null) {
  if (!value) {
    return "Unknown publication date";
  }
  return new Intl.DateTimeFormat(undefined, {
    month: "long",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function formatDuration(totalSeconds: number) {
  const rounded = Math.round(totalSeconds);
  const hours = Math.floor(rounded / 3600);
  const minutes = Math.floor((rounded % 3600) / 60);
  const seconds = rounded % 60;

  if (hours > 0) {
    return `${hours}:${minutes.toString().padStart(2, "0")}:${seconds
      .toString()
      .padStart(2, "0")}`;
  }

  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

function formatTimestamp(totalSeconds: number) {
  const rounded = Math.max(0, Math.floor(totalSeconds));
  const minutes = Math.floor(rounded / 60);
  const seconds = rounded % 60;
  return `${minutes.toString().padStart(2, "0")}:${seconds
    .toString()
    .padStart(2, "0")}`;
}

function normalizeReviewStatus(value: string): ReviewStatus {
  return REVIEW_STATUSES.some((status) => status.value === value)
    ? (value as ReviewStatus)
    : "unreviewed";
}

function truncateText(value: string, maxLength: number) {
  if (value.length <= maxLength) {
    return value;
  }
  return `${value.slice(0, maxLength).trimEnd()}...`;
}

function sortedTurns(turns: ChunkTurn[]) {
  return [...turns].sort((a, b) => a.sort_order - b.sort_order);
}

function buildSpeakerMapLabels(
  chunks: Chunk[],
  segments: Segment[],
  speakerTurns: SpeakerTurn[],
) {
  const labels = new Set(["SPEAKER_00", "SPEAKER_01"]);
  for (const speakerTurn of speakerTurns) {
    addMachineSpeakerLabel(labels, speakerTurn.speaker_label);
  }
  for (const segment of segments) {
    addMachineSpeakerLabel(labels, segment.baseline_speaker);
  }
  for (const chunk of chunks) {
    addMachineSpeakerLabel(labels, chunk.baseline_speaker);
    addMachineSpeakerLabel(labels, chunk.corrected_speaker);
    for (const turn of chunk.turns ?? []) {
      addMachineSpeakerLabel(labels, turn.baseline_speaker);
      addMachineSpeakerLabel(labels, turn.corrected_speaker);
    }
  }
  return [...labels].sort((a, b) => a.localeCompare(b));
}

function addMachineSpeakerLabel(labels: Set<string>, value: string | null) {
  if (!value) {
    return;
  }
  if (value.toUpperCase().startsWith("SPEAKER_")) {
    labels.add(value);
  }
}

function resolveSpeakerLabel(
  speaker: string | null | undefined,
  speakerMap: Record<string, string>,
) {
  if (!speaker) {
    return "Unknown";
  }
  return speakerMap[speaker] || speaker;
}

function buildDefaultSpeakerMap(
  labels: string[],
  speakerMap: Record<string, string>,
  speakerMapTargets: string[],
) {
  return Object.fromEntries(
    labels.map((label, index) => [
      label,
      speakerMap[label] || speakerMapTargets[index] || label,
    ]),
  );
}

function speakerOptionLabel(speaker: string, speakerMap: Record<string, string>) {
  const mapped = resolveSpeakerLabel(speaker, speakerMap);
  return mapped === speaker ? speaker : `${mapped} (${speaker})`;
}

function sectionOrdinal(
  chunks: Chunk[],
  activeChunkIndex: number,
  activeTurnIndex: number,
) {
  let count = 0;
  for (let index = 0; index < chunks.length; index += 1) {
    if (index === activeChunkIndex) {
      return count + Math.min(activeTurnIndex, Math.max(0, chunks[index].turns.length - 1)) + 1;
    }
    count += Math.max(1, chunks[index].turns.length);
  }
  return 0;
}

function jobMessage(job: Job) {
  const progress = Math.round(job.progress * 100);
  const label = job.job_type.replaceAll("_", " ");
  return `${label} ${job.status} (${progress}%)`;
}

function delay(milliseconds: number) {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
}
