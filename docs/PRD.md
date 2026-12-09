# CreatorOS — Product Requirements Document (PRD)

## Purpose

CreatorOS is an AI content department that operates with human supervision:
it discovers content opportunities, researches them, generates scripts and media,
renders videos, validates rights and quality, requires human approval, schedules
and publishes to YouTube and Instagram, then learns from analytics.

## Goals

1. Discover content opportunities across multiple configurable niches.
2. Research topics and verify factual claims.
3. Generate scripts, hooks, captions, titles, storyboards.
4. Generate AI images, videos, voiceovers, subtitles; assemble videos via FFmpeg.
5. Check copyright/licensing/originality/provenance risks.
6. Evaluate content quality before publication.
7. Present finished content for human approval.
8. Schedule and publish approved content.
9. Monitor engagement and analytics; generate strategy.
10. Manage AI/media costs.

## Non-goals for MVP

- No fully autonomous publishing without approval.
- No illegal scraping or voice cloning.
- No fake/mock data presented as real.

## Users

- Solo creator (initial deployment) with multi-niche support.

## Success criteria

- Real end-to-end flow: Idea → Research → Script → Storyboard → Video → Render → Rights → QA → Approval → Schedule → Publish → Analytics.
- Zero-budget default: no paid provider calls without explicit user authorization.
- Human approval required before every publication.
