# Vexa Enterprise Brain — UI/UX Specifications

**Document Version**: 1.0  
**Date**: 2026-08-24  
**Target**: UI/UX Design Team  
**Status**: Ready for Implementation

---

## 📋 Table of Contents

1. [Product Overview](#product-overview)
2. [User Personas](#user-personas)
3. [User Flows](#user-flows)
4. [Feature Visibility & Display](#feature-visibility--display) ⭐ **NEW**
5. [Application-Specific UI Details](#application-specific-ui-details) ⭐ **NEW**
6. [Page Specifications](#page-specifications)
7. [Component Library](#component-library)
8. [Design System](#design-system)
9. [Accessibility Requirements](#accessibility-requirements)
10. [Responsive Design](#responsive-design)
11. [Interaction Patterns](#interaction-patterns)
12. [Technical Integration](#technical-integration)

---

## 📱 Product Overview

### Application Name
**Vexa Enterprise Brain** — Intelligent Meeting Intelligence Platform

### Platform
- Web application (Next.js 15)
- Desktop-ready responsive design
- Target: Modern browsers (Chrome, Firefox, Safari, Edge)

### Primary Users
- Enterprise professionals
- Meeting participants
- Team managers
- Knowledge workers

### Core Value Proposition
- Capture and transcribe meetings automatically
- Enrich speaker information with real names
- Generate intelligent summaries and action items
- Discover insights across all meetings

---

## 👥 User Personas

### Persona 1: Meeting Attendee
- **Name**: Sarah (PM)
- **Age**: 28-35
- **Tech Comfort**: High
- **Goals**: Find information from past meetings, track action items
- **Pain Points**: Can't remember who said what, loses context
- **Session Time**: 5-15 minutes
- **Key Features**: Search, Documents, Agent Chat

### Persona 2: Team Manager
- **Name**: James (Director)
- **Age**: 35-45
- **Tech Comfort**: Medium-High
- **Goals**: Get team insights, track decisions, manage action items
- **Pain Points**: Too many meetings, hard to extract insights
- **Session Time**: 10-30 minutes
- **Key Features**: Knowledge Graph, Analytics, Summaries

### Persona 3: Knowledge Worker
- **Name**: Priya (Analyst)
- **Age**: 25-30
- **Tech Comfort**: High
- **Goals**: Explore information, discover connections, learn
- **Pain Points**: Information scattered across meetings
- **Session Time**: 15-45 minutes
- **Key Features**: Knowledge Graph, Search, Agent Chat

### Persona 4: Admin
- **Name**: Michael (IT Admin)
- **Age**: 30-40
- **Tech Comfort**: Very High
- **Goals**: Configure system, manage settings, ensure compliance
- **Pain Points**: Complex configurations, security concerns
- **Session Time**: 20-60 minutes
- **Key Features**: Settings, Integrations, Admin Panel

---

## 🔄 User Flows

### Flow 1: Capture Meeting
```
Sign In
  ↓
Dashboard (Home)
  ↓
Click "+ New Meeting"
  ↓
Input/Paste Link
  ↓
Consent Modal (Yes/No)
  ↓
Bot Joins → Meeting Transcribing → Meeting Ends
  ↓
Redirect to Meeting Details
```

### Flow 2: Search for Information
```
User on Any Page
  ↓
Click Search Bar (or press /)
  ↓
Type Query
  ↓
See Results
  ├─ From Documents
  ├─ From Knowledge Graph
  └─ From Transcripts
  ↓
Click Result
  ↓
View Details
```

### Flow 3: Ask Agent
```
Open Agent Chat (Sidebar/Modal)
  ↓
Type Question
  ↓
Submit (Cmd+Enter or Button)
  ↓
Agent Processes
  ↓
Show Answer + Sources
  ↓
View Source Meeting
```

### Flow 4: Explore Knowledge Graph
```
Click "Knowledge Graph" Tab
  ↓
See Graph Visualization
  ↓
Search or Browse
  ↓
Click Entity
  ↓
See Related Meetings
  ↓
View Details
```

### Flow 5: View Meeting
```
Documents → Click Meeting
  ↓
Transcript Tab (Default)
  ↓
View Full Transcript with Speakers & Times
  ↓
Other Tabs Available:
  ├─ Summary
  ├─ Notes
  ├─ Recording
  ├─ Participants
  └─ Details
```

### Flow 6: Manage Settings
```
Click Profile Menu (Top Right)
  ↓
Select "Settings"
  ↓
See Settings Categories:
  ├─ Account
  ├─ Notifications
  ├─ Integrations
  └─ Advanced
  ↓
Update Preferences
  ↓
Save (Auto-save or Click Save)
```

---

## 🎯 Feature Visibility & Display

### 1. Speaker Enrichment Status (CRITICAL)

**What Should Be Visible**:
- **Teams Meetings Only**: Speaker enrichment available only for Teams meetings
- **Real Speaker Names**: After meeting completes, show actual names (Harshada Pohane, Nisha Aglave, John Smith, etc.)
- **Generic "Speaker" Labels**: For non-Teams meetings (Google Meet, Zoom), show generic "Speaker" if names unavailable
- **Enrichment Indicator**: Badge showing "✓ Enriched" when real names loaded
- **Loading State**: "Enriching speaker names..." during processing (30-60 seconds after meeting ends)

**How to Display**:
```
Transcript View:

Teams Meeting (Enriched):
├─ 00:15 ✓ Harshada Pohane [Enriched]
│  "Good morning everyone, let's start..."
├─ 00:45 ✓ Nisha Aglave [Enriched]
│  "Thanks Harshada, I'd like to bring up..."
└─ 02:30 ✓ John Smith [Enriched]
   "That's a great point..."

Google Meet (Not Enriched):
├─ 00:15 Speaker 1
│  "Good morning everyone..."
├─ 00:45 Speaker 2
│  "Thanks for that point..."
└─ 02:30 Speaker 3
   "I agree with that approach..."

Processing State (Teams Meeting):
├─ 00:15 🔄 Enriching names...
└─ Meeting transcript shows, names loading...
```

**UI Elements Needed**:
- Badge: "✓ Enriched" (green checkmark + text)
- Badge: "🔄 Enriching..." (spinner + text)
- Badge: "⚠️ No enrichment available" (gray, for non-Teams)
- Tooltip on hover: "Speaker names enriched from Teams transcript"
- Status indicator in meeting header

---

### 2. Meeting Lifecycle Status

**What Should Be Visible**:

| Status | Icon | Color | Display | What's Happening |
|--------|------|-------|---------|------------------|
| JOINING | 🔗 | Blue | "Joining..." | Bot is connecting to meeting |
| TRANSCRIBING | 🎙️ | Blue | "Transcribing..." | Actively capturing audio & transcribing |
| COMPLETED | ✓ | Green | "Completed" | Meeting ended, processing starting |
| PROCESSING | ⚙️ | Orange | "Processing..." | Enriching speakers, generating summary |
| READY | ✓ | Green | "Ready" | All processing done, ready to view |
| ERROR | ⚠️ | Red | "Error: [reason]" | Something went wrong |

**How to Display**:
```
Meeting Card:
┌──────────────────────────────────┐
│ Meeting Title                    │
│ Aug 24, 10:15 - 11:30 AM | 1h15m│
│                                  │
│ Status: 🎙️ Transcribing...      │
│ Speakers found: 5                │
│ Transcript segments: 47           │
│ Speaker enrichment: 🔄 Processing│
│ Summary: ⏳ Generating...         │
│                                  │
│ Participants: Harshada, Nisha,.. │
└──────────────────────────────────┘
```

**Real-time Updates**:
- Update status every 2-3 seconds
- Use WebSocket for live updates
- Show progress: "Processing... 60% complete"
- Auto-refresh when status changes

---

### 3. Consent Management

**What Should Be Visible**:

Before Meeting Capture:
```
┌─────────────────────────────────────┐
│ 🔐 Consent Required                 │
│                                     │
│ Vexa requests permission to:        │
│ ☑ Read Teams transcripts            │
│   (To get real speaker names)       │
│                                     │
│ ☑ Send meeting summaries via email  │
│   (To deliver notes after meeting)  │
│                                     │
│ ☑ Store meeting data temporarily    │
│   (For processing & analysis)       │
│                                     │
│ ┌────────────────────────────────┐ │
│ │ Grant Consent & Join           │ │
│ └────────────────────────────────┘ │
│                                     │
│ ┌────────────────────────────────┐ │
│ │ Deny                           │ │
│ └────────────────────────────────┘ │
│                                     │
│ [Learn about our privacy policy]   │
└─────────────────────────────────────┘
```

**After Granting**:
- Show "✓ Consent Granted" badge in settings
- Option to revoke consent anytime
- Consent history log (when granted, by which user)

---

### 4. Transcript Display with Speaker Names

**What Should Be Visible**:

```
Transcript View (Teams Meeting - Enriched):

┌──────────────────────────────────────────────┐
│ Meeting: Q3 Planning                         │
│ Status: ✓ Enriched (5 speakers identified)  │
├──────────────────────────────────────────────┤
│                                              │
│ 00:15 | Harshada Pohane (You) ✓              │
│       | Good morning everyone, let's start   │
│       | with the Q3 budget discussion        │
│                                              │
│ 00:45 | Nisha Aglave ✓                       │
│       | Thanks Harshada, I'd like to bring   │
│       | up concerns about the timeline       │
│                                              │
│ 02:30 | John Smith ✓                         │
│       | That's a great point. We should     │
│       | consider extending the deadline      │
│                                              │
│ 03:15 | Sarah Johnson ✓                      │
│       | I agree. Let me outline the risks    │
│       | we've identified in our analysis     │
│                                              │
│ 05:45 | Michael Chen ✓                       │
│       | From the technical perspective,     │
│       | here's what we need to account for   │
│                                              │
└──────────────────────────────────────────────┘

Features to Include:
- Speaker name (bold, larger)
- ✓ Enriched badge
- Timestamp (MM:SS from start)
- "(You)" indicator if current user
- Clickable speaker name → filter transcript
- Copy button for each segment
- Segment color-coding (one color per speaker)
```

**Non-Teams Meetings**:
```
Transcript View (Google Meet - Not Enriched):

┌──────────────────────────────────────────────┐
│ Meeting: Team Standup                        │
│ Status: ⚠️ No speaker enrichment (non-Teams)│
├──────────────────────────────────────────────┤
│                                              │
│ 00:15 | Speaker 1                            │
│       | Good morning team, let's sync on     │
│       | current status and blockers          │
│                                              │
│ 00:45 | Speaker 2                            │
│       | My team is on track, no blockers     │
│       | this week                            │
│                                              │
│ Note: 💡 Speaker names from Teams meetings  │
│ are automatically identified. For other     │
│ platforms, names appear as "Speaker 1",     │
│ "Speaker 2", etc.                           │
│                                              │
│ [Add names manually] [Edit transcript]       │
└──────────────────────────────────────────────┘
```

---

### 5. Meeting Summary & Notes

**What Should Be Visible**:

```
Summary Tab:

┌──────────────────────────────────────────────┐
│ Summary & Notes                              │
│ Generated: Aug 24, 11:35 AM                  │
│ Status: ✓ Ready                              │
├──────────────────────────────────────────────┤
│                                              │
│ 📋 KEY POINTS:                               │
│ • Q3 budget approved: $500,000               │
│ • Product launch date: September 1st         │
│ • Team expanded by 2 engineers               │
│ • API migration deadline: August 30th        │
│                                              │
│ ✓ DECISIONS:                                 │
│ ✓ Approved Q3 budget allocation              │
│ ✓ Confirmed launch timeline                  │
│ ✓ Approved hiring for engineering team       │
│                                              │
│ 📌 ACTION ITEMS:                             │
│ • John Smith: Complete API migration         │
│   Due: August 30, 2026                       │
│   Status: 🔄 In Progress                     │
│   Priority: 🔴 High                          │
│                                              │
│ • Sarah Johnson: Prepare product launch      │
│   presentation                               │
│   Due: August 28, 2026                       │
│   Status: ⏳ Not Started                      │
│   Priority: 🔴 High                          │
│                                              │
│ • Michael Chen: Set up infrastructure for    │
│   new team members                           │
│   Due: August 25, 2026                       │
│   Status: ✓ Completed                        │
│   Priority: 🟡 Medium                        │
│                                              │
│ 💬 DISCUSSION HIGHLIGHTS:                    │
│ Nisha raised concerns about API migration   │
│ timeline; team agreed to extend by 5 days.  │
│ This directly impacts the product launch.   │
│                                              │
│ [Download as PDF] [Export to Excel]          │
│ [Send to Team] [Share Link]                  │
│                                              │
└──────────────────────────────────────────────┘
```

**Notes Tab**:
```
Notes Tab:

Meeting: Q3 Planning Discussion
Date: August 24, 2026
Attendees: Harshada Pohane, Nisha Aglave, John Smith, Sarah Johnson, Michael Chen
Duration: 1 hour 15 minutes

AGENDA:
1. Q3 Budget Review
2. Product Launch Timeline
3. Team Expansion
4. API Migration Status

MINUTES:

Q3 Budget Review
- Harshada opened discussion on Q3 spending
- Team reviewed proposed $500K budget
- Nisha and John discussed allocation
- Decision: APPROVED with modifications

Product Launch Timeline
- Sarah presented launch plan for Sept 1
- Timeline was tight but achievable
- Michael raised technical concerns
- Team agreed to extend migration deadline

[Generate with AI] [Edit] [Download] [Send Email]
```

---

### 6. Knowledge Graph Entities

**What Should Be Visible**:

```
Knowledge Graph - Entity Extraction:

When user views a meeting, automatically show:

┌──────────────────────────────────────────────┐
│ Entities Mentioned in This Meeting:          │
├──────────────────────────────────────────────┤
│                                              │
│ PEOPLE:                                      │
│ • Harshada Pohane (You) - Organizer         │
│ • Nisha Aglave - Team Member                 │
│ • John Smith - Developer                     │
│ • Sarah Johnson - Product Manager            │
│ • Michael Chen - Infrastructure              │
│                                              │
│ TOPICS:                                      │
│ • Q3 Budget (#finance)                       │
│ • Product Launch (#product)                  │
│ • API Migration (#tech)                      │
│ • Team Expansion (#hr)                       │
│                                              │
│ DECISIONS:                                   │
│ • Approved Q3 Budget: $500K                  │
│ • Set Launch Date: Sept 1, 2026              │
│ • Extend Migration Deadline: Aug 30→Sep 5    │
│                                              │
│ DATES:                                       │
│ • August 30, 2026 (API migration)            │
│ • August 28, 2026 (Presentation due)         │
│ • September 1, 2026 (Product launch)         │
│                                              │
│ Click any entity to see:                     │
│ • All mentions across meetings               │
│ • Related topics & decisions                 │
│ • Timeline of changes                        │
│                                              │
└──────────────────────────────────────────────┘
```

**In Knowledge Graph View**:
```
Graph Visualization:

Nodes to Display:
┌─────────────┐
│  Q3 Budget  │ (Topic - Blue circle)
│   $500K     │
└─────────────┘
      │
      │ "Approved in" 
      ↓
┌─────────────────────────┐
│  Q3 Planning Meeting     │ (Meeting - Green)
│  Aug 24, 10:15-11:30 AM │
└─────────────────────────┘
      │
   ┌──┴──┬─────┐
   ↓     ↓     ↓
┌──────┐ ┌──────┐ ┌──────┐
│Harshada│Nisha │John  │ (People - Yellow)
└──────┘ └──────┘ └──────┘
   │      │       │
   └──────┼───────┘
          ↓
    ┌──────────────┐
    │ API Migration│ (Topic - Blue)
    │  Deadline    │
    └──────────────┘
```

---

### 7. Real-Time Meeting Transcription

**What Should Be Visible**:

```
During Active Meeting:

┌──────────────────────────────────────────────┐
│ 🎙️ Vexa Bot is Transcribing...              │
│ Meeting: Team Standup                        │
│ Elapsed: 12:45 | Segments: 34 | Speakers: 5 │
├──────────────────────────────────────────────┤
│                                              │
│ Live Transcript (updating):                  │
│                                              │
│ 12:30 | Speaker 1                            │
│       | "Let's discuss the current status    │
│       | of the project. Are we on track?"    │
│                                              │
│ 12:45 | Speaker 2                            │
│       | "Yes, we're on track. The team has   │
│       | completed the first milestone."      │
│       | [Still being transcribed...]          │
│                                              │
│ Real-time Stats:                             │
│ • Transcription accuracy: 96%                │
│ • Segments captured: 34                      │
│ • Speakers identified: 5                     │
│ • Processing lag: < 3 seconds                │
│                                              │
│ [Mute Bot] [Pause Transcription] [Settings]  │
│                                              │
└──────────────────────────────────────────────┘
```

---

### 8. Error & Warning States

**What Should Be Visible**:

```
Transcription Errors:

┌──────────────────────────────────────────────┐
│ ⚠️ Issue with Transcription                  │
│                                              │
│ Transcription service temporarily unavailable│
│                                              │
│ What happened:                               │
│ • Audio was captured successfully            │
│ • Transcription processing failed            │
│                                              │
│ What you can do:                             │
│ ✓ Meeting was recorded (video saved)        │
│ ✓ Recording available for manual review      │
│ ✓ Auto-retry in progress (Attempt 1/3)      │
│                                              │
│ Next steps:                                  │
│ • Vexa will retry processing in 30 minutes   │
│ • You'll receive email when ready            │
│ • Contact support if issue persists          │
│                                              │
│ [Retry Now] [View Recording] [Contact Help]  │
│                                              │
└──────────────────────────────────────────────┘

Speaker Enrichment Errors:

┌──────────────────────────────────────────────┐
│ ℹ️ Speaker Names Not Fully Enriched          │
│                                              │
│ Some speaker names couldn't be matched:      │
│                                              │
│ ✓ Harshada Pohane - Enriched                 │
│ ⚠️ Speaker 2 - No match found                │
│ ✓ Nisha Aglave - Enriched                    │
│ ✓ John Smith - Enriched                      │
│                                              │
│ Why this happens:                            │
│ • Guest not in Teams directory               │
│ • Connection timeout during enrichment       │
│ • Name mismatch (nickname vs full name)      │
│                                              │
│ What you can do:                             │
│ [Edit Names Manually] [Refresh Enrichment]   │
│                                              │
└──────────────────────────────────────────────┘
```

---

## 📊 Application-Specific UI Details

### 1. Teams Integration Features

**What's Visible in UI**:

```
In Meeting Header:
• Platform badge: "🟢 Teams" (blue badge)
• Meeting ID: "449678562337931" (small gray text)
• Option: "View in Teams" (link)

In Transcript:
• Real speaker names (enriched from Teams Graph API)
• Option: "View original Teams transcript"
• Option: "Verify names"

In Settings:
• "Microsoft 365 Connected ✓"
• Last sync time: "2 hours ago"
• Permission status: "Read Transcripts: ✓ Granted"
• Option: "Re-authenticate" / "Disconnect"
```

### 2. Transcription Service Status

**Display in UI**:

```
During Transcription:
┌─────────────────────────────────┐
│ 🎙️ Transcribing...              │
│ Model: Whisper Large v3          │
│ Speed: Real-time (< 3s latency)  │
│ Segments: 23 captured            │
│ Accuracy: 96%                    │
└─────────────────────────────────┘

If Service Down:
┌─────────────────────────────────┐
│ ⚠️ Transcription Service Down    │
│                                 │
│ Audio is being recorded but not  │
│ transcribed. Once service        │
│ recovers, transcription will     │
│ begin automatically.             │
│                                 │
│ Status: Check http://localhost:  │
│         8083                     │
│                                 │
│ [Auto-retry in 30s]              │
│ [Check Status] [Manual Upload]   │
└─────────────────────────────────┘
```

### 3. Notes Generation Service

**Display in UI**:

```
After Meeting Completes:

┌──────────────────────────────────┐
│ Processing Meeting...             │
│                                  │
│ ✓ Transcript ready (1 min)        │
│ 🔄 Enriching speaker names (30s) │
│ 🔄 Generating summary (1-2 min)  │
│ ⏳ Sending email (pending)        │
│                                  │
│ Overall progress: 60%             │
│                                  │
│ Estimated time: 2-3 minutes       │
└──────────────────────────────────┘

When Ready:
┌──────────────────────────────────┐
│ ✓ Meeting Processing Complete!   │
│                                  │
│ Summary generated and sent to:    │
│ • harshada@company.com           │
│ • nisha@company.com              │
│ • john@company.com               │
│                                  │
│ What's ready:                     │
│ ✓ Full transcript                 │
│ ✓ AI-generated summary            │
│ ✓ Action items list               │
│ ✓ Key decisions                   │
│ ✓ Recording available             │
│                                  │
│ [View Summary] [View Transcript]  │
│ [Download PDF] [Share]            │
│                                  │
└──────────────────────────────────┘
```

### 4. Email Delivery Status

**Display in UI**:

```
Meeting Details - Email Tab:

┌──────────────────────────────────┐
│ Email Notifications Sent          │
├──────────────────────────────────┤
│                                  │
│ Meeting Summary Email             │
│ Sent: Aug 24, 11:45 AM           │
│ To: 5 recipients                  │
│ Status: ✓ Delivered               │
│                                  │
│ Recipients:                       │
│ ✓ harshada@company.com            │
│ ✓ nisha@company.com               │
│ ✓ john@company.com                │
│ ✓ sarah@company.com               │
│ ✓ michael@company.com             │
│                                  │
│ [Resend Email] [View Email] [Edit │
│ Recipients] [Unsubscribe]         │
│                                  │
│ Email Content Preview:            │
│ Subject: Q3 Planning Summary      │
│ From: noreply@vexa.ai            │
│ [Show preview]                    │
│                                  │
└──────────────────────────────────┘
```

### 5. Knowledge Base Integration

**Display in UI**:

```
After Meeting Processing:

Knowledge Base Entry Created:
┌──────────────────────────────────┐
│ ℹ️ Meeting Added to Knowledge Base│
│                                  │
│ This meeting's information has    │
│ been indexed and is searchable:   │
│                                  │
│ Searchable Topics:                │
│ • Q3 Budget                       │
│ • Product Launch                  │
│ • API Migration                   │
│ • Team Expansion                  │
│                                  │
│ Indexed Entities:                 │
│ • 5 people identified             │
│ • 8 topics extracted              │
│ • 3 decisions captured            │
│ • 4 action items identified       │
│                                  │
│ You can now:                      │
│ • Search by topic                 │
│ • Ask agent questions             │
│ • Explore in knowledge graph      │
│ • Find related meetings           │
│                                  │
│ [View in Knowledge Graph]         │
│                                  │
└──────────────────────────────────┘
```

### 6. Participant Identification

**Display in UI**:

```
Meeting Details - Participants Tab:

┌──────────────────────────────────┐
│ Participants (5 people)           │
├──────────────────────────────────┤
│                                  │
│ 🟢 Harshada Pohane (You)         │
│    Organizer                      │
│    Spoke: 12 times (~4 min)       │
│    First: 00:15 | Last: 48:30    │
│    [View speaker timeline]        │
│                                  │
│ 🟢 Nisha Aglave ✓ Enriched       │
│    Attendee                       │
│    Spoke: 8 times (~2.5 min)      │
│    First: 00:45 | Last: 45:15    │
│    Email: nisha@company.com       │
│    [Send email] [View profile]    │
│                                  │
│ 🟢 John Smith ✓ Enriched         │
│    Attendee                       │
│    Spoke: 6 times (~2 min)        │
│    First: 02:30 | Last: 42:00    │
│    Email: john@company.com        │
│                                  │
│ 🟢 Sarah Johnson ✓ Enriched       │
│    Attendee                       │
│    Spoke: 5 times (~1.5 min)      │
│    First: 03:15 | Last: 40:30    │
│                                  │
│ 🟢 Michael Chen ✓ Enriched        │
│    Attendee                       │
│    Spoke: 7 times (~2 min)        │
│    First: 05:45 | Last: 43:00    │
│                                  │
│ [Add Participants Manually]       │
│ [Invite Others to View]           │
│                                  │
└──────────────────────────────────┘
```

### 7. Search Functionality

**Display in UI**:

```
Global Search:

User types: "budget"

Results:

DOCUMENTS (3):
1. Q3 Planning Meeting
   Aug 24, 2026 | 1h 15m
   "...discussed the Q3 budget allocation of..."
   ✓ 5 mentions found

2. Budget Review Discussion
   Aug 23, 2026 | 45m
   "...budget constraints and resource..."
   ✓ 3 mentions found

3. Finance Planning Session
   Aug 20, 2026 | 1h
   "...quarterly budget review and..."
   ✓ 2 mentions found

KNOWLEDGE GRAPH (5):
• Q3 Budget (Topic)
  Mentioned in 3 meetings
  Status: Approved ($500K)

• Budget Planning (Concept)
  Related to: Resource Allocation, Finance

• John Smith (Person)
  Associated with: Budget responsibilities

ACTION ITEMS (1):
• Complete budget report for Q3
  Owner: Sarah Johnson
  From: Q3 Planning Meeting

[See all results] [Search settings]
```

---

## 🔄 Real-Time Features to Implement

### WebSocket Events to Display

**Meeting Status Updates**:
```javascript
// Event: meeting_status_changed
{
  meeting_id: 134,
  status: "completed",
  speaker_count: 5,
  segment_count: 47,
  transcription_complete: true,
  enrichment_status: "in_progress",
  enriched_count: 4,
  total_segments: 47
}

// UI Update: Show "🔄 Enriching: 4/47 speakers" in real-time
```

**Transcript Segment Received**:
```javascript
// Event: transcript_segment
{
  meeting_id: 134,
  segment_id: 1,
  speaker: "Speaker 2",  // Until enriched
  text: "Good morning everyone...",
  timestamp: 15,  // Seconds from meeting start
  confidence: 0.96  // Transcription confidence
}

// UI Update: Append segment to transcript in real-time
```

**Speaker Enrichment Complete**:
```javascript
// Event: speaker_enriched
{
  meeting_id: 134,
  segment_id: 1,
  old_speaker: "Speaker 2",
  new_speaker: "Nisha Aglave",
  timestamp: 15,
  enrichment_lag: 2.5  // Seconds from speech end
}

// UI Update: Update "Speaker 2" to "Nisha Aglave" with ✓ badge
```

**Notes Generation Progress**:
```javascript
// Event: notes_generation_progress
{
  meeting_id: 134,
  status: "generating_summary",
  progress: 65,
  estimated_seconds: 45
}

// UI Update: Show progress bar "Generating summary: 65%"
```

**Email Delivery Status**:
```javascript
// Event: email_delivered
{
  meeting_id: 134,
  email_type: "meeting_summary",
  recipients: ["harshada@company.com", "nisha@company.com"],
  status: "delivered",
  timestamp: "2026-08-24T11:45:00Z"
}

// UI Update: Show "✓ Email sent to 5 recipients"
```

---

## 🔐 Feature Flags & Availability

**Display in UI**:

```
Feature Availability (in Help/Settings):

✓ Transcription - ENABLED
  Real-time speech-to-text for all platforms
  
✓ Recording - ENABLED
  Video recording for Teams, Meet, Zoom
  
✓ Teams Speaker Enrichment - ENABLED
  Real speaker names for Teams meetings only
  (Other platforms: Generic "Speaker" labels)
  
✓ Notes Generation - ENABLED
  AI-powered summaries and action items
  
✓ Knowledge Graph - ENABLED
  Connected information across all meetings
  
✓ Agent Chat - ENABLED
  Ask questions about meetings
  
✓ Email Delivery - ENABLED
  Notes sent to meeting attendees
  
✓ Consent Management - ENABLED
  Required before capturing Teams meetings
  
🟡 Custom Jitsi Hosts - PARTIAL
  Only configured hosts: jitsi.company.com
  
Coming Soon:
⏳ Slack Integration
⏳ Calendar Sync
⏳ Advanced Analytics
```

---

## 📈 Metrics & Stats to Display

**In Dashboard**:
```
Quick Stats:

Total Meetings: 47
This Month: 12
This Week: 3

Transcription:
Total Time: 85 hours 30 minutes
Avg Accuracy: 96.2%
Segments: 2,847

Speakers Enriched:
Teams Meetings: 34 (100% enriched)
Unique People: 23
Guest Count: 8

Knowledge Graph:
Topics Indexed: 156
Entities Found: 432
Connections: 1,240

Most Discussed Topics:
1. Q3 Planning (8 mentions)
2. API Migration (6 mentions)
3. Product Launch (5 mentions)
```

---



### Page 1: Sign In / Auth

#### Purpose
Authenticate user with Microsoft 365

#### Layout
```
┌─────────────────────────────────┐
│     VEXA Logo (Centered)        │
├─────────────────────────────────┤
│                                 │
│    "Welcome to Vexa"            │
│    Headline explaining value    │
│                                 │
│    ┌──────────────────────────┐ │
│    │ Sign in with Microsoft  │ │
│    └──────────────────────────┘ │
│                                 │
│    ┌──────────────────────────┐ │
│    │ Sign in with Google     │ │
│    └──────────────────────────┘ │
│                                 │
│    Or sign in with:             │
│    ┌──────────────────────────┐ │
│    │ Email / Password        │ │
│    └──────────────────────────┘ │
│                                 │
└─────────────────────────────────┘
```

#### Elements
- Logo (top, 120x120px)
- Headline (H1, 36px)
- Subheading (body, 16px)
- OAuth buttons (full width, 48px height)
- Email input field
- Password input field
- "Sign in" button (primary color, full width)
- "Create account" link
- "Forgot password?" link
- Footer with terms/privacy

#### States
- Default
- Loading (spinner on button)
- Error (red border on fields, error message)
- Success (redirect to consent)

#### Accessibility
- Semantic HTML buttons
- ARIA labels for inputs
- Focus visible on all interactive elements
- Tab order: Email → Password → Sign in
- Error messages associated with inputs (aria-describedby)

---

### Page 2: Consent

#### Purpose
Request user permission before capturing meetings

#### Layout
```
┌─────────────────────────────────┐
│  ← Back  │  Vexa Consent        │
├─────────────────────────────────┤
│                                 │
│  🔐 "Vexa Needs Your Consent"  │
│                                 │
│  We request permission to:      │
│                                 │
│  ☑ Read meeting transcripts    │
│    From Teams meetings          │
│                                 │
│  ☑ Send email notifications   │
│    Deliver meeting summaries    │
│                                 │
│  ☑ Access your profile         │
│    Know your identity           │
│                                 │
│  ┌────────────────────────────┐ │
│  │ Grant Permission           │ │
│  └────────────────────────────┘ │
│                                 │
│  ┌────────────────────────────┐ │
│  │ Deny                       │ │
│  └────────────────────────────┘ │
│                                 │
│  Learn more about privacy →     │
│                                 │
└─────────────────────────────────┘
```

#### Elements
- Back button (top left)
- Security icon (large, 64x64px)
- Headline (H1, 32px)
- Permission list with checkmarks
- Grant Permission button (green/primary)
- Deny button (secondary/outline)
- "Learn more" link
- Privacy policy link (footer)

#### States
- Default
- Processing (loading state)
- Granted (redirect to dashboard)
- Denied (show error, offer retry)

---

### Page 3: Dashboard (Home)

#### Purpose
Central hub, show recent meetings and quick actions

#### Layout
```
┌─────────────────────────────────────────────────────┐
│ VEXA Logo  Search / ✕     📧 Profile ▼            │
├─────────────────────────────────────────────────────┤
│                                                     │
│  Sidebar:              Main Content:                │
│  • Dashboard  ✓        ┌──────────────────────────┐ │
│  • Documents          │ Welcome, Sarah!           │ │
│  • Knowledge Graph    │                          │ │
│  • Agent Chat         │ Recent Meetings:         │ │
│  • Settings          │ ┌─────────────────────┐  │ │
│                       │ │ Meeting 1 (Today)   │  │ │
│                       │ │ 10:15 - 11:30 AM    │  │ │
│                       │ │ 5 participants      │  │ │
│                       │ │ ✓ Transcript        │  │ │
│                       │ └─────────────────────┘  │ │
│                       │                          │ │
│                       │ ┌─────────────────────┐  │ │
│                       │ │ Meeting 2 (Today)   │  │ │
│                       │ │ 9:00 - 9:45 AM      │  │ │
│                       │ │ 3 participants      │  │ │
│                       │ │ ✓ Transcript        │  │ │
│                       │ └─────────────────────┘  │ │
│                       │                          │ │
│  Quick Actions:       │ ┌─ New Meeting ─────┐   │ │
│  ┌────────────────┐   │ │                    │   │ │
│  │ + New Meeting  │   │ │ Paste Teams link   │   │ │
│  └────────────────┘   │ │                    │   │ │
│  ┌────────────────┐   │ │ ┌────────────────┐ │   │ │
│  │ Search         │   │ │ │ Paste link...  │ │   │ │ 
│  └────────────────┘   │ │ └────────────────┘ │   │ │
│  ┌────────────────┐   │ │                    │   │ │
│  │ Your Meetings  │   │ │ ┌──────┐ ┌──────┐ │   │ │
│  └────────────────┘   │ │ │ Join │ │Cancel│ │   │ │
│                       │ │ └──────┘ └──────┘ │   │ │
│                       │ └────────────────────┘   │ │
│                       └──────────────────────────┘ │
│                                                     │
└─────────────────────────────────────────────────────┘
```

#### Elements
- Header: Logo, Search, Profile menu
- Sidebar: Navigation menu (sticky)
- Main content: Welcome message
- Recent meetings: Card list
- Quick actions: Large buttons
- Modal: "New Meeting" dialog
- Status indicators (✓ Transcript, 🔄 Processing)

#### Components
- Meeting card (title, time, participants, status)
- Action buttons (primary, secondary)
- Input field with placeholder
- Dialog/modal overlay

---

### Page 4: Documents

#### Purpose
View all captured meetings with details

#### Layout
```
┌─────────────────────────────────────────────────────┐
│ VEXA  Search /     📧 Profile                      │
├─────────────────────────────────────────────────────┤
│  📝 Documents                                       │
├─────────────────────────────────────────────────────┤
│                                                     │
│ Filter & Sort:                                      │
│ ┌──────────┬──────────┬──────────┬─────────────┐   │
│ │ Date ▼   │ Status ▼ │ Sort ▼   │ [Search..] │   │
│ └──────────┴──────────┴──────────┴─────────────┘   │
│                                                     │
│ Meeting List:                                       │
│ ┌─────────────────────────────────────────────────┐ │
│ │ Meeting Title                    Aug 24 | 2h  │ │
│ │ 5 Participants • ✓ Transcript • 📝 Summary   │ │
│ │ Harshada, Nisha, John, Sarah, Michael        │ │
│ └─────────────────────────────────────────────────┘ │
│                                                     │
│ ┌─────────────────────────────────────────────────┐ │
│ │ Q3 Planning Discussion           Aug 23 | 1h  │ │
│ │ 3 Participants • ✓ Transcript • 📝 Summary   │ │
│ │ James, Priya, Michael                        │ │
│ └─────────────────────────────────────────────────┘ │
│                                                     │
│ ┌─────────────────────────────────────────────────┐ │
│ │ Team Standup                     Aug 23 | 30m │ │
│ │ 8 Participants • ✓ Transcript • 📝 Summary   │ │
│ │ Team members...                              │ │
│ └─────────────────────────────────────────────────┘ │
│                                                     │
│                      Loading More...                │
│                                                     │
└─────────────────────────────────────────────────────┘
```

#### Elements
- Search bar
- Filter dropdowns (date, status, sort)
- Meeting list (cards or rows)
- Meeting card shows:
  - Title
  - Date & duration
  - Participant count & names
  - Status badges (✓ Transcript, 📝 Summary)
- Pagination or infinite scroll
- Loading indicator

#### Interaction
- Click card to view details
- Hover shows options (Edit, Delete, Share, Export)
- Filter updates list in real-time
- Search highlights matching terms

---

### Page 5: Meeting Details

#### Purpose
View complete meeting information

#### Layout
```
┌─────────────────────────────────────────────────────┐
│ ← Back  Meeting Title           ⋮ Options           │
├─────────────────────────────────────────────────────┤
│  📅 Aug 24, 2026 | 10:15 - 11:30 AM | 1h 15m       │
│  👥 5 Participants: Harshada, Nisha, John, ...      │
├─────────────────────────────────────────────────────┤
│                                                     │
│  ┌────────┬────────┬────────┬────────┬────────┐    │
│  │Transcp.│Summary │ Notes  │Records │Details │    │
│  └────────┴────────┴────────┴────────┴────────┘    │
│                                                     │
│  TRANSCRIPT TAB (Default):                          │
│  ┌─────────────────────────────────────────────┐   │
│  │ 00:15 Harshada Pohane                       │   │
│  │ Good morning everyone, let's start with...  │   │
│  │                                             │   │
│  │ 00:45 Nisha Aglave                         │   │
│  │ Thanks Harshada, I'd like to bring up...   │   │
│  │                                             │   │
│  │ 02:30 John Smith                            │   │
│  │ That's a great point. We should consider... │   │
│  │                                             │   │
│  │ [Show More Transcript...]                   │   │
│  └─────────────────────────────────────────────┘   │
│                                                     │
│  SUMMARY TAB:                                       │
│  ┌─────────────────────────────────────────────┐   │
│  │ Key Points:                                │   │
│  │ • Q3 budget approved at $500K              │   │
│  │ • Launch timeline: September 1st           │   │
│  │ • API migration to be completed by Aug 30  │   │
│  │                                             │   │
│  │ Action Items:                              │   │
│  │ • John: Complete API migration (Aug 30)   │   │
│  │ • Sarah: Prepare presentation (Aug 28)    │   │
│  │                                             │   │
│  │ Decisions:                                 │   │
│  │ • Approved Q3 budget                       │   │
│  │ • Set launch date to Sept 1                │   │
│  └─────────────────────────────────────────────┘   │
│                                                     │
│  NOTES TAB:                                         │
│  [Formatted meeting notes ready to export/share]   │
│                                                     │
└─────────────────────────────────────────────────────┘
```

#### Elements
- Header: Title, date, time, participants
- Tab navigation (sticky)
- Tab content areas
- Speaker labels with timestamps
- Action items with owners & due dates
- Options menu (share, export, delete, pin)
- Recording player (if available)

#### Features
- Scroll sync between transcript and timestamps
- Click speaker to filter their statements
- Search within transcript
- Export options (PDF, Word, CSV)
- Copy text functionality

---

### Page 6: Knowledge Graph

#### Purpose
Explore connected information across meetings

#### Layout
```
┌─────────────────────────────────────────────────────┐
│ VEXA  Search /     📧 Profile                      │
├─────────────────────────────────────────────────────┤
│  🌐 Knowledge Graph                                 │
├─────────────────────────────────────────────────────┤
│                                                     │
│ Search: ┌────────────────────────────────────────┐ │
│         │ Search entities (topics, people...)    │ │
│         └────────────────────────────────────────┘ │
│                                                     │
│ ┌──────────────────────────────────────────────┐   │
│ │                                              │   │
│ │        Graph Visualization                   │   │
│ │        ┌─────┐                               │   │
│ │        │Q3 Bud│─────────┐                   │   │
│ │        └─────┘         │                    │   │
│ │         /  \            V                    │   │
│ │        /    \      ┌────────┐               │   │
│ │       /      \     │Timeline │               │   │
│ │   ┌────┐  ┌─────┐ └────────┘               │   │
│ │   │Q3  │──│James│      │                    │   │
│ │   │Plan│  └─────┘      V                    │   │
│ │   └────┘                                    │   │
│ │      │         ┌──────────┐                 │   │
│ │      └────────→│API Migrat.│                │   │
│ │               └──────────┘                  │   │
│ │               /           \                 │   │
│ │              /             \                │   │
│ │          ┌─────┐         ┌─────┐           │   │
│ │          │John │         │Sarah│           │   │
│ │          └─────┘         └─────┘           │   │
│ │                                              │   │
│ └──────────────────────────────────────────────┘   │
│                                                     │
│ Sidebar - Entity Details:                          │
│ Selected: Q3 Budget                                │
│ Type: Financial Decision                           │
│ Mentioned in: 3 meetings                           │
│ Related Topics:                                    │
│   • Q3 Planning (strong)                           │
│   • Resource Allocation (medium)                   │
│ Latest Update: Aug 24, 2026                        │
│ [View All Mentions] [View Related]                 │
│                                                     │
└─────────────────────────────────────────────────────┘
```

#### Elements
- Search input
- Graph canvas (SVG or WebGL visualization)
- Node types (person, topic, decision, date)
- Edge connections (strong, medium, weak)
- Sidebar for entity details
- Node color coding by type
- Interactive pan/zoom

#### Interaction
- Click node to select and show details
- Hover shows node label
- Drag to pan
- Scroll to zoom
- Right-click for context menu
- Expand/collapse related nodes

---

### Page 7: Agent Chat (ChatGPT-Style with Voice & Database Integration)

#### Purpose
Chat interface for asking questions about meetings with voice input and AI responses powered by database

#### Layout (ChatGPT-Style)
```
┌─────────────────────────────────────────────────────┐
│ VEXA  Search /     📧 Profile                      │
├─────────────────────────────────────────────────────┤
│  💬 Vexa Agent Chat                                 │
├─────────────────────────────────────────────────────┤
│                                                     │
│ New Chat / Previous Conversations ▼                 │
│                                                     │
│ ┌─────────────────────────────────────────────────┐ │
│ │                                                 │ │
│ │                                                 │ │
│ │  Sample Questions:                              │ │
│ │  • "What was the Q3 budget decision?"           │ │
│ │  • "Who's responsible for the API migration?"   │ │
│ │  • "Show me action items from last week"        │ │
│ │                                                 │ │
│ │                                                 │ │
│ │ ┌─────────────────────────────────────────────┐ │ │
│ │ │ You                                    2:45 │ │ │
│ │ │ What was approved in the Q3 planning?      │ │ │
│ │ └─────────────────────────────────────────────┘ │ │
│ │                                                 │ │
│ │ ┌─────────────────────────────────────────────┐ │ │
│ │ │ Vexa Agent                            2:46 │ │ │
│ │ │                                             │ │ │
│ │ │ Based on the Q3 Planning Meeting (Aug 24),  │ │ │
│ │ │ the following items were approved:          │ │ │
│ │ │                                             │ │ │
│ │ │ 1. **Q3 Budget**: $500,000                  │ │ │
│ │ │    - Approved by: James (Director)          │ │ │
│ │ │    - Status: Final decision                 │ │ │
│ │ │    - Mentioned by: Harshada, Nisha          │ │ │
│ │ │                                             │ │ │
│ │ │ 2. **Product Launch Date**: September 1st   │ │ │
│ │ │    - Approved by: Team consensus            │ │ │
│ │ │    - Status: Confirmed                      │ │ │
│ │ │    - Timeline: 8 days remaining             │ │ │
│ │ │                                             │ │ │
│ │ │ 3. **Team Expansion**: +2 Engineers         │ │ │
│ │ │    - Approved by: HR & Finance              │ │ │
│ │ │    - Start Date: September 15th             │ │ │
│ │ │                                             │ │ │
│ │ │ **Sources from Database:**                  │ │ │
│ │ │ 📄 Q3 Planning Meeting (Aug 24, 10:15am)    │ │ │
│ │ │    Speakers: Harshada, Nisha, John, Sarah   │ │ │
│ │ │    Duration: 1h 15m | Segments: 47          │ │ │
│ │ │    [View Full Transcript]                   │ │ │
│ │ │                                             │ │ │
│ │ │ 📄 Budget Review Meeting (Aug 23, 2pm)      │ │ │
│ │ │    Speakers: James, Michael                 │ │ │
│ │ │    Duration: 45m | Segments: 22             │ │ │
│ │ │    [View Full Transcript]                   │ │ │
│ │ │                                             │ │ │
│ │ │ 🔊 [Play Audio Response] [Copy] [Share]     │ │ │
│ │ │                                             │ │ │
│ │ └─────────────────────────────────────────────┘ │ │
│ │                                                 │ │
│ │ ┌─────────────────────────────────────────────┐ │ │
│ │ │ You                                    3:10 │ │ │
│ │ │ Who's responsible for the API migration?    │ │ │
│ │ │ 🎤 [Voice message - 5 seconds]              │ │ │
│ │ └─────────────────────────────────────────────┘ │ │
│ │                                                 │ │
│ │ ┌─────────────────────────────────────────────┐ │ │
│ │ │ Vexa Agent                            3:11 │ │ │
│ │ │ [Generating response...] 🔄                 │ │ │
│ │ │                                             │ │ │
│ │ │ Based on the meetings in your database:     │ │ │
│ │ │                                             │ │ │
│ │ │ **Primary Owner**: John Smith               │ │ │
│ │ │ - Role: Senior Developer                    │ │ │
│ │ │ - Assigned in: Q3 Planning (Aug 24)         │ │ │
│ │ │ - Deadline: August 30, 2026                 │ │ │
│ │ │ - Priority: 🔴 High                         │ │ │
│ │ │ - Status: 🔄 In Progress (60%)              │ │ │
│ │ │                                             │ │ │
│ │ │ **Related Action Items:**                   │ │ │
│ │ │ • Complete phase 1: APIs (Due Aug 28)       │ │ │
│ │ │ • Testing & validation (Due Aug 30)         │ │ │
│ │ │ • Documentation (Due Aug 30)                │ │ │
│ │ │                                             │ │ │
│ │ │ **Key Discussions:**                        │ │ │
│ │ │ Nisha raised timeline concerns in Q3        │ │ │
│ │ │ Planning. Team agreed to extend from        │ │ │
│ │ │ Aug 25 to Aug 30 (5-day extension).         │ │ │
│ │ │                                             │ │ │
│ │ │ **Sources from Database:**                  │ │ │
│ │ │ 📄 Q3 Planning Meeting (Aug 24)              │ │ │
│ │ │    Timestamp: 25:30 (John assigned)         │ │ │
│ │ │    [Jump to Timestamp]                      │ │ │
│ │ │                                             │ │ │
│ │ │ 📄 Project Status Update (Aug 22)            │ │ │
│ │ │    Timestamp: 12:45 (Progress discussed)    │ │ │
│ │ │    [Jump to Timestamp]                      │ │ │
│ │ │                                             │ │ │
│ │ │ 🔊 [Play Audio Response] [Copy] [Share]     │ │ │
│ │ │                                             │ │ │
│ │ └─────────────────────────────────────────────┘ │ │
│ │                                                 │ │
│ └─────────────────────────────────────────────────┘ │
│                                                     │
│ Input Area (Bottom):                                │
│ ┌─────────────────────────────────────────────────┐ │
│ │ 📎  [Your message here...] | 🎤 ➔            │ │
│ │     Type or use voice input                      │ │
│ │                                                 │ │
│ │ Keyboard: Type message → Press Cmd+Enter        │ │
│ │ Voice: Click 🎤 → Speak → Auto-send             │ │
│ └─────────────────────────────────────────────────┘ │
│                                                     │
└─────────────────────────────────────────────────────┘
```

#### Voice Input Feature (Audio Icon)

**Voice Recording UI**:
```
Normal State:
┌──────────────────────────────┐
│ [Message input] ... [🎤]     │
│ Type or click microphone      │
└──────────────────────────────┘

When Clicking Microphone:
┌──────────────────────────────┐
│ 🎤 Recording...               │
│ [Waveform Animation]           │
│ 00:05 (elapsed time)           │
│ [Stop] [Cancel]                │
└──────────────────────────────┘

Recording in Progress:
- Show real-time waveform animation
- Display elapsed time (00:05, 00:10, etc.)
- Allow stop/cancel
- Visual feedback (red recording indicator)

After Recording:
┌──────────────────────────────┐
│ 🎤 Voice message (5 seconds)   │
│ [Play ▶️] [Re-record] [Send]   │
│                                │
│ OR                             │
│                                │
│ Transcription:                 │
│ "What was the Q3 budget?"     │
│ [Edit text] [Clear] [Send]    │
└──────────────────────────────┘
```

**Voice Input Implementation**:
```
User Flow:
1. Click 🎤 icon in chat input
2. Browser requests microphone permission
3. User speaks their question
4. Audio is captured (max 60 seconds)
5. Display waveform in real-time
6. After speaking, show transcription
7. User can edit text if needed
8. Click [Send] to submit

API Integration:
- Voice → Browser Web Audio API
- Audio sent to transcription service (port 8083)
- Transcription returned as text
- Text sent to agent via existing API
- Response generated from database
```

#### Chat Output Features (Database-Driven)

**Response Structure**:
```
Vexa Agent Response Format:

┌─ Direct Answer ─────────────────────────┐
│ Paragraph-style answer to the question  │
│ (1-3 sentences main answer)             │
└─────────────────────────────────────────┘

┌─ Structured Data (if applicable) ─────┐
│ • Key Point 1: Value                  │
│ • Key Point 2: Value                  │
│ • Key Point 3: Value                  │
│                                       │
│ **Subheading**:                       │
│ - Sub-item 1                          │
│ - Sub-item 2                          │
│ - Sub-item 3                          │
└─────────────────────────────────────────┘

┌─ Sources from Database ─────────────────┐
│ 📄 Meeting Name (Date, Time)            │
│    Speakers: Person 1, Person 2         │
│    Duration: Xm Ym | Segments: N        │
│    Relevant Timestamps: 25:30, 45:15    │
│    [View Full Transcript]               │
│                                         │
│ 📄 Meeting Name 2 (Date, Time)          │
│    [View Full Transcript]               │
└─────────────────────────────────────────┘

┌─ Actions ───────────────────────────────┐
│ 🔊 [Play Audio] [Copy] [Share] [More]  │
└─────────────────────────────────────────┘
```

**Data Sources (Database Integration)**:
- Transcriptions table → Full transcript text
- Meetings table → Meeting metadata
- Segments table → Speaker segments with timestamps
- Platform_settings → Speaker names, enrichment status
- Notes table → Generated summaries
- Knowledge_graph table → Entities and relationships

#### Elements
- Chat bubbles (right for user, left for agent)
- User message: Light background, rounded, right-aligned
- Agent message: Darker background, rounded, left-aligned
- Voice message indicator: 🎤 with duration
- Source cards: Meeting title, speakers, duration, clickable
- Microphone button: Bottom right of input
- Play audio button: For text-to-speech output
- Timestamps: Clickable to jump to transcript
- Loading state: Animated dots or skeleton
- Typing indicator: "Vexa Agent is thinking..."

#### Interaction
- **Voice Input**: Click 🎤 → Record → Edit (optional) → Send
- **Text Input**: Type → Cmd+Enter or click send
- **Send on Timeout**: Auto-send voice after 3 seconds of silence
- **Edit Transcription**: Click to edit voice transcription before sending
- **View Sources**: Click meeting link to jump to transcript
- **Jump to Timestamp**: Click timestamp to view that part of transcript
- **Play Response**: Click 🔊 to hear AI response read aloud
- **Copy Message**: Copy agent response to clipboard
- **Clear Chat**: Delete conversation history

#### Data Integration Points
```
1. Input Processing:
   Text → API → Database search
   Voice → Transcription → API → Database search

2. Database Queries:
   SELECT * FROM transcriptions WHERE meeting_id IN (...)
   SELECT * FROM meetings WHERE id IN (...)
   SELECT * FROM segments WHERE speaker LIKE '%...%'
   SELECT * FROM notes WHERE meeting_id IN (...)
   SELECT * FROM knowledge_graph WHERE entity LIKE '%...%'

3. Response Generation:
   - Query results from multiple tables
   - Format into readable response
   - Extract relevant timestamps
   - Get speaker names (enriched from platform_settings)
   - Return with source citations

4. Output Formatting:
   - Natural language response
   - Structured bullet points
   - Source links with metadata
   - Timestamps for navigation
   - Action buttons
```

#### Voice Features (Text-to-Speech)

**Audio Output**:
- Click 🔊 button to hear agent response
- Uses browser TTS API
- Play, pause, speed controls
- Auto-generated, no pre-recorded responses
- Works offline (browser native)

#### Chat Features (ChatGPT Parity)

| Feature | Implementation |
|---------|-----------------|
| Conversation History | Saved per session, stored in DB |
| Previous Chats | List sidebar with recent conversations |
| Clear Chat | Delete current conversation |
| Export Chat | Download as PDF or text |
| Search in Chat | Search current conversation history |
| Copy Responses | Copy button on each message |
| Share Chat | Generate shareable link |
| Regenerate Response | Resubmit question for new answer |
| Voice Recording | Browser Web Audio API |
| Text-to-Speech | Browser TTS API |
| Typing Indicator | "Vexa Agent is thinking..." |
| Error Handling | Retry, suggest alternatives |
| Context Memory | Remembers previous questions in session |

---

### Page 8: Settings

#### Purpose
User configuration and preferences

#### Layout
```
┌─────────────────────────────────────────────────────┐
│ VEXA  Search /     📧 Profile                      │
├─────────────────────────────────────────────────────┤
│  ⚙️ Settings                                        │
├─────────────────────────────────────────────────────┤
│                                                     │
│ Sidebar:                Main Content:               │
│ • Account           ┌──────────────────────────┐   │
│ • Notifications  ✓  │ Account Settings         │   │
│ • Integrations      │                          │   │
│ • Privacy          │ Name:                    │   │
│ • Advanced         │ [Sarah Johnson        ] │   │
│                    │                          │   │
│                    │ Email:                   │   │
│                    │ sarah@company.com        │   │
│                    │                          │   │
│                    │ Organization:            │   │
│                    │ Acme Corp                │   │
│                    │                          │   │
│                    │ Role:                    │   │
│                    │ Project Manager          │   │
│                    │                          │   │
│                    │ Timezone:                │   │
│                    │ [America/New_York    ▼] │   │
│                    │                          │   │
│                    │ Language:                │   │
│                    │ [English              ▼] │   │
│                    │                          │   │
│                    │ [Change Password]        │   │
│                    │ [Download Data]          │   │
│                    │ [Delete Account]         │   │
│                    │                          │   │
│                    │ [Save Changes]           │   │
│                    └──────────────────────────┘   │
│                                                     │
└─────────────────────────────────────────────────────┘

Notifications Tab:
│ Email Notifications                              │
│ ☑ Send summary after each meeting                │
│ ☑ Send action item reminders                     │
│ ☑ Notify when new insights are found             │
│ ☐ Weekly digest                                  │
│                                                  │
│ Browser Notifications                            │
│ ☑ Meeting capture started                        │
│ ☑ Meeting capture ended                          │
│ ☐ Speaker enrichment complete                    │
│                                                  │
│ [Save]                                           │

Integrations Tab:
│ Microsoft 365                    [Connected ✓]   │
│ Last sync: 2 hours ago                          │
│ [Disconnect] [Re-authenticate]                  │
│                                                  │
│ Google Calendar                  [Connect]       │
│ Auto-import meeting invites                      │
│                                                  │
│ Slack Integration                [Coming Soon]  │
│ Share summaries to Slack channels                │
│                                                  │
│ [Save]                                           │

Privacy Tab:
│ Data Retention                                   │
│ Keep meeting recordings for: [90 days        ▼] │
│                                                  │
│ Data Sharing                                     │
│ ☐ Allow team members to see my meetings         │
│ ☑ Allow organization admins to access data      │
│                                                  │
│ Consent                                          │
│ [Manage Consent] [View Consent History]         │
│                                                  │
│ [Save]                                           │
```

#### Elements
- Sidebar navigation (sticky)
- Settings sections (Account, Notifications, etc.)
- Input fields
- Checkboxes
- Dropdowns
- Toggle switches
- Save button
- Status badges (Connected, Pending, Coming Soon)
- Link buttons

#### Features
- Auto-save on some fields
- Confirmation on destructive actions
- Integration status display
- Change password form
- Download personal data
- Account deletion warning

---

## 🎨 Design System

### Color Palette

#### Primary Colors
```
Primary Blue: #0066FF (Links, CTAs, accents)
Primary Green: #10B981 (Success, approved)
Primary Red: #EF4444 (Errors, delete, denied)
Primary Gray: #6B7280 (Text, borders)
```

#### Semantic Colors
```
Success: #10B981 (Checkmarks, approvals)
Warning: #F59E0B (Caution, pending)
Error: #EF4444 (Errors, failures)
Info: #3B82F6 (Information, notes)
Neutral: #E5E7EB (Borders, dividers)
```

#### Backgrounds
```
Light: #FFFFFF (Main background)
Gray-50: #F9FAFB (Secondary background)
Gray-100: #F3F4F6 (Tertiary background)
Dark: #1F2937 (Dark mode option)
```

### Typography

#### Font Families
```
Primary: 'Inter', -apple-system, BlinkMacSystemFont (Sans-serif)
Monospace: 'Fira Code', 'Courier New' (Code blocks)
```

#### Font Sizes
```
H1: 36px, weight 700, line-height 1.2
H2: 28px, weight 700, line-height 1.3
H3: 24px, weight 600, line-height 1.4
H4: 20px, weight 600, line-height 1.4
Body: 16px, weight 400, line-height 1.5
Small: 14px, weight 400, line-height 1.5
Caption: 12px, weight 400, line-height 1.4
```

#### Font Weights
```
Regular: 400
Medium: 500
Semibold: 600
Bold: 700
```

### Spacing Scale
```
2px, 4px, 8px, 12px, 16px, 24px, 32px, 48px, 64px, 96px
(Used for padding, margin, gaps)
```

### Border Radius
```
Small: 4px (small components, pills)
Medium: 8px (cards, buttons)
Large: 12px (modals, panels)
Full: 9999px (circles, avatars)
```

### Shadows
```
Subtle: 0 1px 2px rgba(0,0,0,0.05)
Light: 0 1px 3px rgba(0,0,0,0.1), 0 1px 2px rgba(0,0,0,0.06)
Medium: 0 4px 6px rgba(0,0,0,0.1), 0 2px 4px rgba(0,0,0,0.06)
Dark: 0 10px 15px rgba(0,0,0,0.1), 0 4px 6px rgba(0,0,0,0.05)
```

---

## 🧩 Component Library

### 1. Buttons

#### Primary Button
```
Background: #0066FF
Text: White, 16px, Bold
Padding: 12px 24px
Border-radius: 8px
Min-width: 120px
Hover: #0052CC (darker blue)
Active: #003D99
Disabled: #B3D9FF (light blue), opacity 0.5
```

#### Secondary Button
```
Background: Transparent
Border: 1px #0066FF
Text: #0066FF, 16px, Bold
Hover: Background #F0F7FF
Active: Background #E6F0FF
```

#### Icon Button
```
Background: Transparent
Icon: 24x24px
Padding: 8px
Border-radius: 4px
Hover: Background #F3F4F6
```

### 2. Input Fields

#### Text Input
```
Height: 44px
Padding: 12px 16px
Border: 1px #D1D5DB
Border-radius: 8px
Font: 16px
Focus: Border #0066FF, Shadow light blue
Error: Border #EF4444, Error text below
```

#### Select Dropdown
```
Height: 44px
Padding: 12px 16px
Display selected value + chevron icon
On focus: Show dropdown with options
```

### 3. Cards

#### Meeting Card
```
Padding: 16px
Border: 1px #E5E7EB
Border-radius: 8px
Background: White
Hover: Shadow light
Click: Highlight or navigate

Elements:
- Title (H3, 20px)
- Metadata (small, gray)
- Status badges
- Quick actions (on hover)
```

### 4. Badges/Tags

```
Padding: 4px 8px
Font-size: 12px
Border-radius: 4px

Status Badge:
- Completed: Green background
- Processing: Yellow background
- Error: Red background

Participant Badge:
Background: Light gray
Icon + Name
Clickable (shows profile)
```

### 5. Avatar

```
Size options: 24px, 32px, 48px, 64px
Border-radius: full
Background: Color-coded by user
Text: Initials (white, bold)
Image: Profile photo (if available)
```

### 6. Modal/Dialog

```
Overlay: Black, 40% opacity
Content: White, border-radius 12px
Max-width: 500px
Padding: 24px
Header: Title (H2) + Close button (top-right)
Body: Content area
Footer: Action buttons (right-aligned)
Animation: Fade in + slight scale up
```

### 7. Navigation Tabs

```
Height: 48px
Border-bottom: 2px
Tab item padding: 16px 24px
Inactive: Gray text
Active: #0066FF text + #0066FF underline
Font: 16px
```

---

## ♿ Accessibility Requirements

### WCAG 2.1 AA Compliance

#### Text
- Minimum contrast ratio 4.5:1 for normal text
- Minimum contrast ratio 3:1 for large text (18px+)
- Color should not be the only way to convey information

#### Keyboard Navigation
- All interactive elements keyboard accessible
- Tab order logical and predictable
- Focus visible (highlight or outline)
- No keyboard traps

#### Screen Readers
- Semantic HTML (button, link, heading, etc.)
- ARIA labels for inputs (aria-label, aria-describedby)
- ARIA live regions for dynamic content
- Alt text for all images
- Landmark regions (nav, main, aside)

#### Buttons & Links
- Button: Used for actions (submit, cancel)
- Link: Used for navigation
- Clear, descriptive text
- Icons with labels (or aria-label)

#### Forms
- Label associated with input (for attribute)
- Error messages linked (aria-describedby)
- Success messages announced (aria-live)
- Placeholder is not a label substitute

#### Color
- Don't rely solely on color to convey meaning
- Use patterns, icons, text labels
- Color-blind friendly palette

#### Motion
- Respect prefers-reduced-motion
- No auto-playing animations
- Can be paused/stopped

#### Language
- lang attribute on <html>
- Mark language changes in content
- Clear, simple language

---

## 📱 Responsive Design

### Breakpoints
```
Mobile: < 640px
Tablet: 640px - 1024px
Desktop: > 1024px
Wide: > 1280px
```

### Layout Adaptations

#### Mobile (< 640px)
- Single column layout
- Full-width cards
- Hamburger menu (sidebar becomes modal)
- Larger touch targets (48px minimum)
- Reduced padding (12px instead of 24px)
- Simplified navigation

#### Tablet (640px - 1024px)
- 2-column layout where applicable
- Sidebar visible (narrow)
- Cards responsive width
- Touch-friendly spacing

#### Desktop (> 1024px)
- Multi-column layout
- Full sidebar
- Optimized spacing
- Hover states

### Responsive Images
- Use srcset for different screen densities
- Use picture element for art direction
- Max-width: 100% on all images
- Aspect ratio containers (avoid layout shift)

### Text Responsiveness
- Font sizes scale with breakpoints
- H1: 36px (desktop), 28px (tablet), 24px (mobile)
- Body: 16px (all), 14px (mobile)

---

## 🎬 Interaction Patterns

### Loading States
```
Skeleton: Gray placeholder (shape of content)
Spinner: Circular animation, centered
Progress: Progress bar with percentage
Timing: Show after 200ms (avoid flashing)
```

### Error States
```
Inline Error: Red border + error icon + message
Toast Error: Slide in from top, auto-dismiss after 5s
Modal Error: Show in alert modal
Color: #EF4444 (red)
Icon: ⚠️ or ✕
```

### Success States
```
Toast: "Meeting captured successfully" (green, 3s)
Icon: ✓ checkmark
Color: #10B981 (green)
Animation: Brief celebration animation (optional)
```

### Hover Effects
- Card: Subtle shadow increase, slight color change
- Button: Darker shade, slight scale up (1.02)
- Link: Underline on hover
- Icon: Background highlight, scale slightly
- Transition: 150ms ease-in-out

### Focus Indicator
- Outline: 2px solid #0066FF
- Offset: 2px
- Border-radius: 4px
- Visible on keyboard navigation

### Transitions
```
Button hover: 150ms ease-in-out
Modal appear: 200ms ease-out
Sidebar: 250ms ease-in-out
Color change: 100ms ease-in-out
Position change: 150ms ease-in-out
```

### Microinteractions

#### Button Click
1. User clicks button
2. Button becomes active (pressed state)
3. Action executes (API call, navigation)
4. Success/error feedback

#### Input Focus
1. User clicks input
2. Border becomes blue, shadow appears
3. Placeholder fades
4. Cursor ready for input
5. Suggestions appear (if available)

#### Message Send (Chat)
1. User types message
2. Click send / press Cmd+Enter
3. Message appears immediately (optimistic update)
4. Spinner shows on message
5. Checkmark appears when sent
6. Agent response flows in with timestamp

---

## 🔗 Technical Integration

### API Endpoints (Frontend Integration Points)

#### Authentication
```
POST /api/auth/signin → Authenticate user
POST /api/auth/consent → Get/post consent status
GET /api/auth/session → Get current session
POST /api/auth/signout → Sign out user
```

#### Meetings
```
GET /api/meetings → List all meetings
GET /api/meetings/:id → Get meeting details
POST /api/meetings/:id/segments → Get transcript
GET /api/meetings/:id/summary → Get summary
GET /api/meetings/:id/recording → Get recording URL
```

#### Search
```
GET /api/search?q=query → Global search
GET /api/knowledge-graph/search?q=query → Graph search
```

#### Agent Chat (with Voice & Database Integration)
```
POST /api/agent/chat
  Body: {
    message: string,
    conversation_id?: string,
    include_sources?: boolean,
    voice_input?: boolean
  }
  Returns: {
    response: string,
    sources: [{meeting_id, title, timestamp, snippet}],
    timestamps: [array of relevant times],
    conversation_id: string,
    audio_url?: string (for TTS)
  }

POST /api/agent/transcribe-voice
  Body: audio blob or base64
  Returns: {
    text: string,
    confidence: number
  }

GET /api/agent/chat/history
  Query: ?conversation_id=X&limit=50
  Returns: [{role, content, sources, timestamp}]

POST /api/agent/chat/clear
  Body: {conversation_id}
  Returns: {status: "cleared"}

GET /api/agent/chat/export
  Query: ?conversation_id=X&format=pdf|text
  Returns: download file
```

#### Settings
```
GET /api/settings → Get user settings
PUT /api/settings → Update settings
POST /api/settings/integrations → Manage integrations
```

### WebSocket Events (Real-time)

```
meeting:status_changed → Meeting status update
meeting:transcript_segment → New transcript received
meeting:processing_complete → Meeting processing done
search:results_updated → Search results changed
```

### Data Models

#### Meeting Object
```json
{
  "id": 134,
  "title": "Q3 Planning",
  "platform": "teams",
  "status": "completed",
  "start_time": "2026-08-24T10:15:00Z",
  "end_time": "2026-08-24T11:30:00Z",
  "duration_minutes": 75,
  "participants": [
    {
      "id": "user_1",
      "name": "Harshada Pohane",
      "email": "harshada@company.com"
    }
  ],
  "segment_count": 10,
  "has_recording": true,
  "has_summary": true
}
```

#### Segment Object
```json
{
  "id": 1,
  "meeting_id": 134,
  "speaker": "Harshada Pohane",
  "start_time": 15,
  "end_time": 45,
  "text": "Good morning everyone..."
}
```

#### Agent Message (with Voice & Database Sources)
```json
{
  "id": "msg_1",
  "role": "user|assistant",
  "content": "What was approved in the Q3 meeting?",
  "voice_input": false,
  "sources": [
    {
      "meeting_id": 134,
      "title": "Q3 Planning Meeting",
      "date": "2026-08-24",
      "time": "10:15",
      "duration_minutes": 75,
      "speakers": ["Harshada Pohane", "Nisha Aglave", "John Smith"],
      "relevant_timestamps": [25, 45, 120],
      "snippet": "Q3 budget of $500,000 was approved by the team..."
    },
    {
      "meeting_id": 132,
      "title": "Budget Review",
      "date": "2026-08-23",
      "time": "14:00",
      "duration_minutes": 45,
      "speakers": ["James", "Michael"],
      "relevant_timestamps": [15, 30],
      "snippet": "Final approval for Q3 budget allocation..."
    }
  ],
  "created_at": "2026-08-24T14:30:00Z",
  "audio_url": "data:audio/wav;base64,..."
}
```

#### Agent Chat - Database Queries

**Query 1: Search Meetings by Topic**
```sql
SELECT 
  m.id, m.title, m.start_time, m.platform,
  COUNT(DISTINCT t.speaker) as speaker_count,
  COUNT(t.id) as segment_count
FROM meetings m
LEFT JOIN transcriptions t ON m.id = t.meeting_id
WHERE 
  (m.title ILIKE '%budget%' 
   OR EXISTS (
     SELECT 1 FROM transcriptions 
     WHERE meeting_id = m.id 
     AND text ILIKE '%budget%'
   ))
  AND m.status = 'completed'
  AND m.platform IN ('teams', 'google_meet', 'zoom')
GROUP BY m.id
ORDER BY m.end_time DESC
LIMIT 5;
```

**Query 2: Find Speaker Information**
```sql
SELECT DISTINCT
  t.speaker,
  ps.value->>'display_name' as enriched_name,
  COUNT(DISTINCT t.meeting_id) as meetings_count,
  SUM(CAST(t.end_time - t.start_time AS FLOAT)) as total_speaking_time
FROM transcriptions t
LEFT JOIN platform_settings ps ON ps.key = 'teams_graph_oauth'
WHERE t.text ILIKE '%api migration%'
  AND t.meeting_id IN (
    SELECT id FROM meetings WHERE status = 'completed'
  )
GROUP BY t.speaker, ps.value
ORDER BY total_speaking_time DESC;
```

**Query 3: Extract Action Items**
```sql
SELECT 
  n.meeting_id,
  m.title as meeting_title,
  m.start_time,
  n.action_item,
  n.owner,
  n.due_date,
  n.status,
  n.priority
FROM notes n
JOIN meetings m ON n.meeting_id = m.id
WHERE 
  (n.action_item ILIKE '%api migration%'
   OR n.owner ILIKE '%john%')
  AND m.status = 'completed'
ORDER BY n.due_date ASC;
```

**Query 4: Find Decision Statements**
```sql
SELECT 
  m.id as meeting_id,
  m.title,
  m.start_time,
  t.segment_id,
  t.speaker,
  t.start_time as timestamp,
  t.text as decision_text
FROM meetings m
JOIN transcriptions t ON m.id = t.meeting_id
WHERE 
  (t.text ILIKE '%approved%' 
   OR t.text ILIKE '%decided%'
   OR t.text ILIKE '%agreed%')
  AND m.platform = 'teams'
  AND m.status = 'completed'
ORDER BY m.end_time DESC
LIMIT 20;
```

**Query 5: Knowledge Graph Entities**
```sql
SELECT 
  ke.id,
  ke.entity_name,
  ke.entity_type,
  COUNT(DISTINCT km.meeting_id) as mention_count,
  ARRAY_AGG(DISTINCT km.meeting_id) as meeting_ids,
  MAX(km.created_at) as last_mentioned
FROM knowledge_entities ke
LEFT JOIN knowledge_mentions km ON ke.id = km.entity_id
WHERE 
  ke.entity_name ILIKE '%q3%'
  OR ke.entity_type = 'decision'
GROUP BY ke.id
ORDER BY mention_count DESC;
```

#### Agent Response Generation Flow

```
User Input:
"What was the Q3 budget decision?"
        ↓
Parse Intent:
- Topic: "Q3 Budget"
- Question Type: "Decision"
- Entity: "Q3"
        ↓
Database Queries (Parallel):
1. Find meetings mentioning Q3 Budget
2. Find decision statements about budget
3. Find action items related to decision
4. Extract speaker names & timestamps
5. Get enriched speaker data
        ↓
Process Results:
- Rank by relevance
- Extract timestamps
- Get enriched names from platform_settings
- Fetch snippet text from transcriptions
        ↓
Generate Response:
"The Q3 Budget of $500,000 was approved in the Q3 Planning Meeting on Aug 24..."
        ↓
Format Sources:
- Meeting title, date, time
- Speakers involved
- Relevant timestamps
- Snippet of discussion
        ↓
Return Response:
{
  response: "The Q3 Budget...",
  sources: [{meeting_id, title, speakers, timestamps}],
  created_at: "2026-08-24T14:30:00Z"
}
```

#### Voice Input Implementation

**Browser-Side (Frontend)**:
```javascript
// Capture audio
navigator.mediaDevices.getUserMedia({audio: true})
  .then(stream => {
    // Record audio using Web Audio API
    const mediaRecorder = new MediaRecorder(stream);
    mediaRecorder.ondataavailable = (event) => {
      // Send to backend for transcription
      fetch('/api/agent/transcribe-voice', {
        method: 'POST',
        body: event.data
      })
      .then(r => r.json())
      .then(data => {
        // Display transcription
        // Allow user to edit
        // Send as message
      })
    };
    mediaRecorder.start();
  });
```

**Backend (Python/FastAPI)**:
```python
@app.post("/api/agent/transcribe-voice")
async def transcribe_voice(audio: UploadFile = File(...)):
    # Save audio temporarily
    audio_data = await audio.read()
    
    # Send to transcription service
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://host.docker.internal:8083/v1/audio/transcriptions",
            files={"file": audio_data},
            data={"model": "whisper-1"}
        )
    
    result = response.json()
    return {
        "text": result.get("text", ""),
        "confidence": result.get("confidence", 0.95)
    }
```

#### Chat Message Storage

**Table: chat_conversations**
```sql
CREATE TABLE chat_conversations (
  id UUID PRIMARY KEY,
  user_id VARCHAR(255),
  title VARCHAR(255),
  created_at TIMESTAMP,
  updated_at TIMESTAMP,
  is_archived BOOLEAN DEFAULT false
);
```

**Table: chat_messages**
```sql
CREATE TABLE chat_messages (
  id UUID PRIMARY KEY,
  conversation_id UUID REFERENCES chat_conversations(id),
  role VARCHAR(50), -- 'user' or 'assistant'
  content TEXT,
  voice_input BOOLEAN DEFAULT false,
  voice_url VARCHAR(500),
  sources JSONB, -- Array of source references
  created_at TIMESTAMP
);
```

### Performance Targets
- First Contentful Paint: < 1.5s
- Largest Contentful Paint: < 2.5s
- Cumulative Layout Shift: < 0.1
- Time to Interactive: < 3.5s

### Browser Support
- Chrome/Edge: Latest 2 versions
- Firefox: Latest 2 versions
- Safari: Latest 2 versions
- Mobile: iOS Safari 12+, Chrome Android latest

---

## 📋 Implementation Checklist

### Phase 1: Authentication (Week 1)
- [ ] Sign In page
- [ ] Consent modal
- [ ] Session management
- [ ] OAuth flow integration

### Phase 2: Dashboard & Navigation (Week 2)
- [ ] Dashboard/Home page
- [ ] Sidebar navigation
- [ ] Top header (search, profile)
- [ ] Page routing

### Phase 3: Documents & Meetings (Week 3)
- [ ] Documents page (list, filter, search)
- [ ] Meeting details page
- [ ] Transcript display
- [ ] Summary/Notes display

### Phase 4: Knowledge Graph (Week 4)
- [ ] Graph visualization component
- [ ] Search functionality
- [ ] Entity details sidebar
- [ ] Interactive pan/zoom

### Phase 5: Agent Chat (Week 5)
- [ ] Chat interface
- [ ] Message display
- [ ] Source linking
- [ ] Real-time updates

### Phase 6: Settings (Week 6)
- [ ] Settings page structure
- [ ] Account settings
- [ ] Notification preferences
- [ ] Integration management

### Phase 7: Polish & Testing (Week 7)
- [ ] Responsive design testing
- [ ] Accessibility audit
- [ ] Performance optimization
- [ ] Cross-browser testing
- [ ] User acceptance testing

---

## 📞 Design Handoff Notes

### For Developers
- Use Next.js 15 with React
- Implement design system as CSS modules or Tailwind
- Follow semantic HTML structure
- Implement all ARIA attributes
- Test with accessibility tools (axe, WAVE)
- Use Web Vitals for performance monitoring

### For QA
- Test on mobile, tablet, desktop
- Test keyboard navigation
- Test with screen readers
- Test all error/loading states
- Test API integration with backend
- Load testing on list pages

### For Product
- Validate user flows with real users
- Gather feedback on information hierarchy
- Test search effectiveness
- Monitor user engagement metrics
- Plan analytics implementation

---

## 📞 Contact & Clarifications

**Design Lead**: [Your Name]  
**Date**: 2026-08-24  
**Version**: 1.0  
**Status**: Ready for Implementation

For questions or clarifications, please reach out to the design team.

---

**Document prepared for**: Vexa Enterprise Brain UI/UX Implementation  
**Scope**: Complete web application redesign and new feature UIs
