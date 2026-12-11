import { useState, useEffect } from "react";
import { API_TIMEOUT_MS, PORTFOLIO_API_BASE } from "../constants";

export interface PortfolioProject {
  title: string;
  deployed_url: string;
  description: string;
  technology: string;
  emoji?: string;
}

export interface PortfolioInfo {
  github?: string;
  github_url?: string;
  email: string;
}

function extractResults<T>(payload: unknown): T[] {
  if (Array.isArray(payload)) {
    return payload as T[];
  }
  if (
    typeof payload === "object" &&
    payload !== null &&
    "results" in payload &&
    Array.isArray(payload.results)
  ) {
    return payload.results as T[];
  }
  return [];
}

let projectsPromise: Promise<PortfolioProject[]> | null = null;
let infoPromise: Promise<PortfolioInfo | null> | null = null;

function fetchProjectsOnce(): Promise<PortfolioProject[]> {
  projectsPromise ??= fetch(`${PORTFOLIO_API_BASE}/projects/`, {
    signal: AbortSignal.timeout(API_TIMEOUT_MS),
  })
    .then((res) => {
      if (!res.ok) {
        throw new Error(`Portfolio projects request failed (${res.status})`);
      }
      return res.json() as Promise<unknown>;
    })
    .then((data) => extractResults<PortfolioProject>(data))
    .catch((err: unknown) => {
      if (import.meta.env.DEV) {
        console.error(err);
      }
      projectsPromise = null;
      return [];
    });
  return projectsPromise;
}

function fetchInfoOnce(): Promise<PortfolioInfo | null> {
  infoPromise ??= fetch(`${PORTFOLIO_API_BASE}/info/`, {
    signal: AbortSignal.timeout(API_TIMEOUT_MS),
  })
    .then((res) => {
      if (!res.ok) {
        throw new Error(`Portfolio info request failed (${res.status})`);
      }
      return res.json() as Promise<unknown>;
    })
    .then((data) => {
      const results = extractResults<PortfolioInfo>(data);
      return results.length > 0 ? results[0] : null;
    })
    .catch((err: unknown) => {
      if (import.meta.env.DEV) {
        console.error(err);
      }
      infoPromise = null;
      return null;
    });
  return infoPromise;
}

export function usePortfolioData(): {
  projects: PortfolioProject[];
  info: PortfolioInfo | null;
} {
  const [projects, setProjects] = useState<PortfolioProject[]>([]);
  const [info, setInfo] = useState<PortfolioInfo | null>(null);

  useEffect(() => {
    let isMounted = true;

    void fetchProjectsOnce().then((loadedProjects) => {
      if (isMounted) {
        setProjects(loadedProjects);
      }
    });

    void fetchInfoOnce().then((loadedInfo) => {
      if (isMounted && loadedInfo) {
        setInfo(loadedInfo);
      }
    });

    return () => {
      isMounted = false;
    };
  }, []);

  return { projects, info };
}
