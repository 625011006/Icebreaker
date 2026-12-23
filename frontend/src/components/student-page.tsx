"use client";

import { CopyIcon } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { saveProfile, useAccount } from "@/lib/account";
import { link } from "@/lib/links";
import {
  LONGEST,
  NEW_PROFILE,
  SCHOOLS,
  type StudentProfile,
} from "@/lib/student-profile";
import { type Theme, setTheme, useTheme } from "@/lib/theme";
import { AccountSettings } from "./account-settings";
import { Notice } from "./notice";
import { ResumeField } from "./resume-field";
import { StudentFields } from "./student-fields";

type SaveState = "" | "saving" | "saved" | "failed";

function SaveNote({ state }: { state: SaveState }) {
  return (
    <span role="status" className={state === "failed" ? "text-destructive" : ""}>
      {state === "saved" && "Saved."}
      {state === "failed" && "That wasn’t saved. Check your connection and try again."}
    </span>
  );
}

/** A setting with a few choices. It takes effect as soon as one is picked. */
function Choice({
  id,
  label,
  hint,
  value,
  choices,
  disabled,
  onPick,
}: {
  id: string;
  label: string;
  hint: string;
  value: string;
  choices: Record<string, string>;
  disabled?: boolean;
  onPick: (value: string) => void;
}) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <Select value={value} disabled={disabled} onValueChange={onPick}>
        <SelectTrigger id={id} className="w-full" aria-describedby={`${id}-hint`}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {Object.entries(choices).map(([choice, text]) => (
            <SelectItem key={choice} value={choice}>
              {text}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <p id={`${id}-hint`} className="text-sm text-muted-foreground">
        {hint}
      </p>
    </div>
  );
}

function Appearance() {
  return (
    <Choice
      id="theme"
      label="Appearance"
      hint="For this browser only."
      value={useTheme()}
      choices={{ system: "Same as my device", light: "Light", dark: "Dark" }}
      onPick={(theme) => setTheme(theme as Theme)}
    />
  );
}

/** The settings that belong to the profile. Each is saved when it is changed. */
function DraftSettings({ profile }: { profile: StudentProfile }) {
  const [state, setState] = useState<SaveState>("");

  async function change(part: Partial<StudentProfile>) {
    setState("saving");
    setState((await saveProfile({ ...profile, ...part })) ? "saved" : "failed");
  }

  return (
    <>
      <Choice
        id="fill"
        label="My name, year and major in drafts"
        hint="Drafts you already edited or saved stay as they are."
        value={profile.fill_drafts ? "fill" : "blank"}
        choices={{ fill: "Fill them in for me", blank: "Leave them blank" }}
        disabled={state === "saving"}
        onPick={(value) => void change({ fill_drafts: value === "fill" })}
      />
      <Choice
        id="follow-up"
        label="Remind me to follow up"
        hint="For emails you mark as sent from now on. The reminder shows here on the site."
        // Words, because objects put keys that are numbers in their own order.
        value={`in ${profile.follow_up_days}`}
        choices={{ "in 7": "After a week", "in 14": "After two weeks", "in 0": "Never" }}
        disabled={state === "saving"}
        onPick={(value) => void change({ follow_up_days: Number(value.slice(3)) })}
      />
      <p className="empty:hidden">
        <SaveNote state={state} />
      </p>
    </>
  );
}

function Editor({ profile, email }: { profile: StudentProfile; email: string }) {
  // The settings are saved on their own, so the form only holds what the student writes.
  const [fields, setFields] = useState(() => {
    const { name, school, major, year, interests, about } = profile;
    return { name, school, major, year, interests, about };
  });
  const [state, setState] = useState<SaveState>("");
  const [copied, setCopied] = useState("");

  function change(part: Partial<typeof fields>) {
    setFields({ ...fields, ...part });
    setState("");
    setCopied("");
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setState("saving");
    const next = { ...fields, name: fields.name.trim(), interests: fields.interests.trim() };
    setState((await saveProfile({ ...profile, ...next })) ? "saved" : "failed");
  }

  async function copyAbout() {
    try {
      await navigator.clipboard.writeText(fields.about);
      setCopied("Copied");
    } catch {
      setCopied("Your browser blocked copying. Select the text and copy it.");
    }
  }

  const saveRow = (
    <div className="flex flex-wrap items-center gap-3">
      <Button disabled={state === "saving"}>{state === "saving" ? "Saving…" : "Save"}</Button>
      <SaveNote state={state} />
    </div>
  );

  return (
    <Tabs defaultValue="profile" className="mt-6 gap-8">
      <TabsList aria-label="Your profile" className="w-full">
        <TabsTrigger value="profile">Profile</TabsTrigger>
        <TabsTrigger value="about">About</TabsTrigger>
        <TabsTrigger value="resume">Resume</TabsTrigger>
        <TabsTrigger value="settings">Settings</TabsTrigger>
      </TabsList>
      <TabsContent value="profile">
        <form className="space-y-6" onSubmit={save}>
          <div className="space-y-2">
            <Label htmlFor="name">Name</Label>
            <Input
              id="name"
              autoComplete="name"
              maxLength={LONGEST.name}
              aria-describedby="name-hint"
              value={fields.name}
              onChange={(event) => change({ name: event.target.value })}
            />
            <p id="name-hint" className="text-sm text-muted-foreground">
              The way you sign your emails.
            </p>
          </div>
          <Choice
            id="school"
            label="School"
            hint="IceBreaker only covers UCI for now."
            value={fields.school}
            choices={SCHOOLS}
            onPick={(school) => change({ school })}
          />
          <StudentFields fields={fields} onChange={change} />
          {saveRow}
          {(profile.major || profile.interests) && (
            <p>
              <a
                href={link({ matches: true })}
                className="text-primary underline underline-offset-4"
              >
                See professors for me
              </a>
            </p>
          )}
        </form>
      </TabsContent>
      <TabsContent value="about">
        <form className="space-y-6" onSubmit={save}>
          <div className="space-y-2">
            <div className="flex h-8 items-center justify-between">
              <Label htmlFor="about">About you</Label>
              {fields.about && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="-mr-3 text-primary"
                  onClick={copyAbout}
                >
                  <CopyIcon />
                  Copy
                </Button>
              )}
            </div>
            <p id="about-hint" className="text-sm text-muted-foreground">
              Classes you liked, projects, skills, and what drew you to research. Professors
              don’t see this. It’s here for you to copy into your emails.
            </p>
            <Textarea
              id="about"
              rows={8}
              className="min-h-48"
              maxLength={LONGEST.about}
              aria-describedby="about-hint"
              value={fields.about}
              onChange={(event) => change({ about: event.target.value })}
            />
            <p className="flex justify-between gap-4 text-sm text-muted-foreground">
              <span role="status">{copied}</span>
              <span>
                {fields.about.length} of {LONGEST.about}
              </span>
            </p>
          </div>
          {saveRow}
        </form>
      </TabsContent>
      <TabsContent value="resume">
        <ResumeField />
      </TabsContent>
      <TabsContent value="settings" className="space-y-6">
        <DraftSettings profile={profile} />
        <Appearance />
        <AccountSettings email={email} />
      </TabsContent>
    </Tabs>
  );
}

/** The student's own profile and settings. A professor's listing is in profile-page.tsx. */
export function StudentPage({
  email,
  name,
  isProfessor,
}: {
  email: string;
  name: string;
  isProfessor: boolean;
}) {
  const { status, hasProfiles, profile } = useAccount();
  const editable = status === "ready" && hasProfiles && !isProfessor;
  return (
    <article className="max-w-xl">
      <h1 className="font-display text-3xl font-bold tracking-tight">
        {isProfessor ? "Your account" : profile?.name || name || "Your profile"}
      </h1>
      {editable ? (
        <Editor profile={profile ?? { ...NEW_PROFILE, name }} email={email} />
      ) : (
        <div className="mt-6 space-y-6">
          {status === "ready" && !isProfessor && (
            <Notice title="Profiles aren’t turned on yet">
              Soon you can add your major, year and resume here.
            </Notice>
          )}
          {status === "loading" && (
            <p role="status" className="text-muted-foreground">
              Loading your profile…
            </p>
          )}
          <Appearance />
          <AccountSettings email={email} />
        </div>
      )}
    </article>
  );
}
