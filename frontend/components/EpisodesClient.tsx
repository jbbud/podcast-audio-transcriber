"use client";

import { Database, ExternalLink, RefreshCw, Rss } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { ingestRss, listEpisodes, updateEpisodeSplit } from "@/lib/api";
import type { Episode, EpisodeSplit } from "@/types/episodes";
import { SplitSelect } from "@/components/SplitSelect";
import { StatusBadge } from "@/components/StatusBadge";

const DEFAULT_FEED_URL = "";

export function EpisodesClient() {
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [feedUrl, setFeedUrl] = useState(DEFAULT_FEED_URL);
  const [loading, setLoading] = useState(true);
  const [ingesting, setIngesting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const splitCounts = useMemo(() => {
    return episodes.reduce<Record<EpisodeSplit, number>>(
      (counts, episode) => {
        counts[episode.split] += 1;
        return counts;
      },
      { unset: 0, train: 0, validation: 0, test: 0, exclude: 0 },
    );
  }, [episodes]);

  async function loadEpisodes() {
    setLoading(true);
    setError(null);
    try {
      setEpisodes(await listEpisodes());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load episodes");
    } finally {
      setLoading(false);
    }
  }

  async function handleIngest() {
    setIngesting(true);
    setError(null);
    setMessage(null);
    try {
      const response = await ingestRss(feedUrl);
      setEpisodes(await listEpisodes());
      setMessage(
        `${response.summary.parsed} parsed, ${response.summary.created} new, ${response.summary.updated} updated`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "RSS ingestion failed");
    } finally {
      setIngesting(false);
    }
  }

  async function handleSplitChange(episodeId: number, split: EpisodeSplit) {
    setEpisodes((current) =>
      current.map((episode) =>
        episode.id === episodeId ? { ...episode, split } : episode,
      ),
    );
    try {
      const updated = await updateEpisodeSplit(episodeId, split);
      setEpisodes((current) =>
        current.map((episode) => (episode.id === episodeId ? updated : episode)),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Split update failed");
      void loadEpisodes();
    }
  }

  useEffect(() => {
    void loadEpisodes();
  }, []);

  return (
    <>
      <div className="page-heading">
        <div>
          <h1 className="page-title">Episodes</h1>
          <p className="page-subtitle">
            {episodes.length} episodes / {splitCounts.train} train /{" "}
            {splitCounts.validation} validation / {splitCounts.test} test
          </p>
        </div>
      </div>

      <section className="panel" aria-label="RSS ingestion">
        <div className="ingest-bar">
          <input
            className="input"
            value={feedUrl}
            onChange={(event) => setFeedUrl(event.target.value)}
            aria-label="RSS feed URL"
            placeholder="Leave blank to use backend RSS_FEED_URL"
          />
          <button
            className="button"
            type="button"
            onClick={handleIngest}
            disabled={ingesting}
            title="Ingest RSS feed"
          >
            <Rss size={16} aria-hidden="true" />
            {ingesting ? "Ingesting" : "Ingest"}
          </button>
          <button
            className="button secondary icon-button"
            type="button"
            onClick={loadEpisodes}
            disabled={loading}
            title="Refresh episodes"
          >
            <RefreshCw size={16} aria-hidden="true" />
          </button>
        </div>
        {message ? <div className="notice">{message}</div> : null}
        {error ? <div className="notice error">{error}</div> : null}

        <div className="table-wrap">
          <table className="episode-table">
            <thead>
              <tr>
                <th>Episode</th>
                <th>Published</th>
                <th>Status</th>
                <th>Split</th>
                <th>Audio</th>
              </tr>
            </thead>
            <tbody>
              {episodes.map((episode) => (
                <tr key={episode.id}>
                  <td>
                    <div className="episode-title">
                      <Link href={`/episodes/${episode.id}`}>{episode.title}</Link>
                      <span>{episode.rss_guid ?? "No guid"}</span>
                    </div>
                  </td>
                  <td>{formatDate(episode.published_at)}</td>
                  <td>
                    <StatusBadge status={episode.status} />
                  </td>
                  <td>
                    <SplitSelect
                      value={episode.split}
                      onChange={(split) => handleSplitChange(episode.id, split)}
                    />
                  </td>
                  <td>
                    <a
                      className="button secondary icon-button"
                      href={episode.enclosure_url}
                      target="_blank"
                      rel="noreferrer"
                      title="Open enclosure audio"
                    >
                      <ExternalLink size={16} aria-hidden="true" />
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!loading && episodes.length === 0 ? (
            <div className="empty-state">
              <Database size={22} aria-hidden="true" />
            </div>
          ) : null}
        </div>
      </section>
    </>
  );
}

function formatDate(value: string | null) {
  if (!value) {
    return "Unknown";
  }
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(new Date(value));
}
