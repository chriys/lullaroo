"use client";

import { Check, ExternalLink, Eye, EyeOff, KeyRound, ShieldCheck, Trash2, X } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/Button";
import { useUserKeys } from "@/hooks/useUserKeys";
import { removeAccountKeys, saveAccountKeys } from "@/lib/account-keys";
import { ApiError, api } from "@/lib/api";
import { cn } from "@/lib/format";
import {
  EMPTY_KEYS,
  LLM_PRESETS,
  hasLlmKey,
  hasVoiceKey,
  type UserKeys,
} from "@/lib/keys";

type CheckResult = { ok: boolean; detail: string };

const EFFORTS = ["", "none", "minimal", "low", "medium", "high"];

/** Every key header, empty when the field is empty, so a test uses the form only. */
function formHeaders(keys: UserKeys): Record<string, string> {
  return {
    "X-LLM-Base-URL": keys.llmBaseUrl.trim(),
    "X-LLM-API-Key": keys.llmApiKey.trim(),
    "X-LLM-Model": keys.llmModel.trim(),
    "X-LLM-Reasoning-Effort": keys.llmReasoningEffort.trim(),
    "X-ElevenLabs-API-Key": keys.elevenlabsApiKey.trim(),
    "X-Google-TTS-API-Key": keys.googleTtsApiKey.trim(),
    "X-Fal-Key": keys.falKey.trim(),
  };
}

export function KeysForm() {
  const { keys: saved, ready } = useUserKeys();
  const [keyMode, setKeyMode] = useState<string | null>(null);

  useEffect(() => {
    api
      .config()
      .then((config) => setKeyMode(config.features.key_mode ?? null))
      .catch(() => undefined);
  }, []);
  const optional = keyMode === "fallback";
  const [form, setForm] = useState<UserKeys>(EMPTY_KEYS);
  const [loaded, setLoaded] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [results, setResults] = useState<Record<string, CheckResult>>({});
  const [checkError, setCheckError] = useState<string | null>(null);

  useEffect(() => {
    if (ready && !loaded) {
      const preset = LLM_PRESETS.find((item) => item.id === saved.llmPreset) ?? LLM_PRESETS[0];
      setForm(
        saved.llmBaseUrl || saved.llmApiKey
          ? saved
          : {
              ...saved,
              llmPreset: preset.id,
              llmBaseUrl: preset.baseUrl,
              llmModel: preset.model,
              llmReasoningEffort: preset.reasoningEffort ?? "",
            },
      );
      setLoaded(true);
    }
  }, [ready, loaded, saved]);

  const preset = LLM_PRESETS.find((item) => item.id === form.llmPreset) ?? LLM_PRESETS.at(-1)!;
  const dirty = loaded && JSON.stringify(form) !== JSON.stringify(saved);
  const complete = hasLlmKey(form) && hasVoiceKey(form);

  function update<K extends keyof UserKeys>(name: K, value: UserKeys[K]) {
    setForm((current) => ({ ...current, [name]: value }));
    setNotice(null);
  }

  function choosePreset(id: string) {
    const next = LLM_PRESETS.find((item) => item.id === id);
    if (!next) return;
    setForm((current) => ({
      ...current,
      llmPreset: id,
      llmBaseUrl: next.baseUrl || (id === "custom" ? current.llmBaseUrl : ""),
      llmModel: next.model,
      llmReasoningEffort: next.reasoningEffort ?? "",
    }));
    setResults({});
    setNotice(null);
  }

  async function save() {
    setSaving(true);
    try {
      await saveAccountKeys(form);
      setNotice(
        complete ? "Saved to your account." : "Saved to your account — still missing a required key.",
      );
    } catch (error) {
      setNotice(
        error instanceof ApiError ? `Not saved: ${error.detail}` : "Not saved — try again.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    setSaving(true);
    try {
      await removeAccountKeys();
      setForm({
        ...EMPTY_KEYS,
        llmBaseUrl: LLM_PRESETS[0].baseUrl,
        llmModel: LLM_PRESETS[0].model,
        llmReasoningEffort: LLM_PRESETS[0].reasoningEffort ?? "",
      });
      setResults({});
      setNotice("Keys removed from your account.");
    } catch (error) {
      setNotice(
        error instanceof ApiError ? `Not removed: ${error.detail}` : "Not removed — try again.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function test() {
    setChecking(true);
    setCheckError(null);
    setResults({});
    try {
      const response = await api.checkKeys(formHeaders(form));
      setResults(response.results);
      if (!Object.keys(response.results).length) setCheckError("Add at least one key to test.");
    } catch (error) {
      setCheckError(error instanceof ApiError ? error.detail : "The keys could not be tested.");
    } finally {
      setChecking(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <header>
        <p className="eyebrow mb-2.5 text-amber/80">Your keys</p>
        <h1 className="display text-[2.3rem] leading-tight text-cream">
          Run the studio on your own accounts
        </h1>
        <p className="pretty mt-2 max-w-2xl text-[0.86rem] leading-relaxed text-muted">
          {optional
            ? "Optional here: without your own keys, the studio's shared keys are used. Anything you add here is used instead, on your quota — a writing model, a narration engine, or both."
            : keyMode === "server"
              ? "This studio runs on its own shared keys, so keys entered here are not used."
              : "Episodes are written and narrated with your keys, so they use your quota. You need a writing model and one narration engine; pictures are optional."}
        </p>
        <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-sage/20 bg-sage/[0.04] px-3.5 py-3 text-[0.72rem] leading-relaxed text-muted">
          <ShieldCheck className="mt-0.5 size-4 shrink-0 text-sage" />
          <p>
            Keys are saved to your account, encrypted, so they are still here after a refresh,
            when you sign in again or on another device. Only you can see them; the studio uses
            them for your episodes and never writes them to logs or episode files.
          </p>
        </div>
      </header>

      <section className="panel p-5 sm:p-6">
        <StepTitle index="01" title="Writing model" status={hasLlmKey(form)} required={!optional} />
        <div className="mt-4 flex flex-wrap gap-2">
          {LLM_PRESETS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => choosePreset(item.id)}
              aria-pressed={item.id === form.llmPreset}
              className={cn(
                "rounded-lg border px-3 py-1.5 text-[0.74rem] transition",
                item.id === form.llmPreset
                  ? "border-amber/40 bg-amber/[0.08] text-cream"
                  : "border-white/[0.08] text-muted hover:border-white/15 hover:text-cream",
              )}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="mt-5 grid gap-4 sm:grid-cols-2">
          <Field
            id="llm-base-url"
            label="API URL (OpenAI-compatible)"
            value={form.llmBaseUrl}
            onChange={(value) => update("llmBaseUrl", value)}
            placeholder="https://…/v1"
          />
          <Field
            id="llm-model"
            label="Model"
            value={form.llmModel}
            onChange={(value) => update("llmModel", value)}
            placeholder={form.llmPreset === "openrouter" ? "e.g. anthropic/claude-…" : "model name"}
          />
          <SecretField
            id="llm-key"
            label="API key"
            value={form.llmApiKey}
            onChange={(value) => update("llmApiKey", value)}
            link={preset.keyUrl}
          />
          <div>
            <label className="label" htmlFor="llm-effort">
              Reasoning effort (thinking models)
            </label>
            <select
              id="llm-effort"
              className="field"
              value={form.llmReasoningEffort}
              onChange={(event) => update("llmReasoningEffort", event.target.value)}
            >
              {EFFORTS.map((effort) => (
                <option key={effort} value={effort}>
                  {effort || "provider default"}
                </option>
              ))}
            </select>
          </div>
        </div>
        <ResultLine result={results.llm} />
      </section>

      <section className="panel p-5 sm:p-6">
        <StepTitle
          index="02"
          title="Narration"
          status={hasVoiceKey(form)}
          required={!optional}
          hint={optional ? "Optional" : "At least one"}
        />
        <div className="mt-5 grid gap-4 sm:grid-cols-2">
          <div>
            <SecretField
              id="elevenlabs-key"
              label="ElevenLabs key"
              value={form.elevenlabsApiKey}
              onChange={(value) => update("elevenlabsApiKey", value)}
              link="https://elevenlabs.io/app/settings/api-keys"
            />
            <ResultLine result={results.elevenlabs} />
          </div>
          <div>
            <SecretField
              id="google-tts-key"
              label="Google Cloud TTS key"
              value={form.googleTtsApiKey}
              onChange={(value) => update("googleTtsApiKey", value)}
              link="https://console.cloud.google.com/apis/credentials"
            />
            <ResultLine result={results.google_tts} />
          </div>
        </div>
      </section>

      <section className="panel p-5 sm:p-6">
        <StepTitle index="03" title="Pictures" status={Boolean(form.falKey)} hint="Optional" />
        <p className="mt-2 text-[0.72rem] leading-relaxed text-muted">
          Without a fal.ai key, episode pictures are drawn as cinematic gradients.
        </p>
        <div className="mt-4 sm:w-1/2 sm:pr-2">
          <SecretField
            id="fal-key"
            label="fal.ai key"
            value={form.falKey}
            onChange={(value) => update("falKey", value)}
            link="https://fal.ai/dashboard/keys"
          />
          <ResultLine result={results.fal} />
        </div>
      </section>

      <div className="flex flex-wrap items-center gap-3">
        <Button variant="primary" onClick={() => void save()} loading={saving} disabled={!loaded || !dirty} icon={<KeyRound className="size-4" />}>
          Save keys
        </Button>
        <Button onClick={() => void test()} loading={checking} disabled={!loaded}>
          Test keys
        </Button>
        <Button variant="ghost" onClick={() => void remove()} disabled={saving} icon={<Trash2 className="size-4" />}>
          Remove my keys
        </Button>
        {notice ? <p className="text-[0.74rem] text-sage">{notice}</p> : null}
      </div>
      {checkError ? <p className="text-[0.74rem] text-rose">{checkError}</p> : null}
      <p className="text-[0.68rem] leading-relaxed text-faint">
        Testing sends one tiny request to each provider (a few tokens for the writing model;
        free account checks for narration).
      </p>
    </div>
  );
}

function StepTitle({
  index,
  title,
  status,
  required,
  hint,
}: {
  index: string;
  title: string;
  status: boolean;
  required?: boolean;
  hint?: string;
}) {
  return (
    <div className="flex items-center justify-between gap-3">
      <div className="flex items-baseline gap-3">
        <span className="font-mono text-[0.6rem] tracking-[0.18em] text-amber/70">{index}</span>
        <h2 className="display text-[1.45rem] leading-tight text-cream">{title}</h2>
        {hint ? (
          <span className="font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint">
            {hint}
          </span>
        ) : null}
      </div>
      <span
        className={cn(
          "rounded-full border px-2 py-0.5 font-mono text-[0.5rem] uppercase tracking-[0.14em]",
          status
            ? "border-sage/30 text-sage"
            : required
              ? "border-amber/30 text-amber"
              : "border-white/10 text-faint",
        )}
      >
        {status ? "Set" : required ? "Required" : "Not set"}
      </span>
    </div>
  );
}

function Field({
  id,
  label,
  value,
  onChange,
  placeholder,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}) {
  return (
    <div>
      <label className="label" htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        className="field font-mono text-[0.8rem]"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        autoComplete="off"
        spellCheck={false}
      />
    </div>
  );
}

function SecretField({
  id,
  label,
  value,
  onChange,
  link,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  link?: string;
}) {
  const [shown, setShown] = useState(false);
  return (
    <div>
      <div className="flex items-center justify-between">
        <label className="label" htmlFor={id}>
          {label}
        </label>
        {link ? (
          <a
            href={link}
            target="_blank"
            rel="noreferrer"
            className="mb-[0.55rem] flex items-center gap-1 font-mono text-[0.5rem] uppercase tracking-[0.14em] text-faint hover:text-amber"
          >
            Get a key <ExternalLink className="size-2.5" />
          </a>
        ) : null}
      </div>
      <div className="relative">
        <input
          id={id}
          type={shown ? "text" : "password"}
          className="field pr-11 font-mono text-[0.8rem]"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          autoComplete="off"
          spellCheck={false}
        />
        <button
          type="button"
          onClick={() => setShown((current) => !current)}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-faint hover:text-cream"
          aria-label={shown ? `Hide ${label}` : `Show ${label}`}
        >
          {shown ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
        </button>
      </div>
    </div>
  );
}

function ResultLine({ result }: { result?: CheckResult }) {
  if (!result) return null;
  return (
    <p
      className={cn(
        "mt-2 flex items-start gap-1.5 text-[0.7rem] leading-relaxed",
        result.ok ? "text-sage" : "text-rose",
      )}
    >
      {result.ok ? (
        <Check className="mt-0.5 size-3 shrink-0" />
      ) : (
        <X className="mt-0.5 size-3 shrink-0" />
      )}
      <span className="break-all">{result.detail}</span>
    </p>
  );
}
