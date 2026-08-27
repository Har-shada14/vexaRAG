# Vexa Enterprise Brain — Help & Guide

## 👋 Welcome!

**Vexa Enterprise Brain** helps you capture, transcribe, and understand your meetings with AI-powered intelligence.

---

## ⚡ Quick Start (3 Steps)

### 1. **Sign In**
- Click "Sign In" in the top right
- Choose your Microsoft 365 account
- Grant permissions when prompted

### 2. **Start a Meeting**
- Click **"+ New Meeting"**
- Paste your Teams/Meet/Zoom link
- Click **"Join"** to start capturing

### 3. **Review Results**
- When meeting ends, go to **Documents**
- Click the meeting to view transcript
- See speaker names, summary, and notes

---

## 🎯 Main Features

### 📝 Documents
View all captured meetings with:
- Full transcripts (with speaker names)
- AI-generated summaries
- Action items and decisions
- Meeting recordings

**Tip**: Click a meeting to see details, or search by topic/date

### 🌐 Knowledge Graph
Explore all meetings as a connected map:
- Search by topic (e.g., "budget", "project status")
- See which meetings discuss similar topics
- Find related people and decisions
- Discover patterns across all meetings

**Tip**: Use search to quickly find information across all meetings

### 💬 Agent Chat
Ask questions about your meetings:
- Type any question about meeting content
- AI copilot searches all meetings
- Get answers with source references

**Example questions**:
- "What was decided about the Q3 budget?"
- "Who needs to complete the API migration?"
- "Which meetings discussed the new feature?"

### ⚙️ Settings
Configure your experience:
- Notification preferences
- Email settings (for notes delivery)
- Calendar integration
- Integration options

---

## 🔐 Privacy & Permissions

### Consent
- You grant consent before meeting capture begins
- You can see consent status in the UI
- Consent can be changed anytime in Settings

### Microsoft 365 Permissions
We request access to:
- **Read Transcripts**: To get official speaker names from Teams
- **Send Mail**: To deliver meeting notes to attendees
- **User Profile**: To identify you and your organization

---

## 🆘 Troubleshooting

### "Transcription not working"
✓ Check your internet connection
✓ Ensure microphone is enabled
✓ Try rejoining the meeting

### "Speaker names showing as 'Speaker'"
✓ This is normal for non-Teams meetings (Google Meet, Zoom)
✓ Teams meetings automatically enrich speaker names
✓ Refresh the page after meeting completes

### "Can't see meeting in Documents"
✓ Meeting must be completed (not just ended)
✓ Wait 30 seconds for processing
✓ Refresh the page
✓ Check Documents tab again

### "Notes not sent to email"
✓ Check SMTP is configured in Settings
✓ Verify sender email is valid
✓ Check spam folder

### "Knowledge Graph empty"
✓ Graph builds when meetings complete
✓ Wait for all meetings to finish processing
✓ Search requires indexed content (takes ~1 min per meeting)

---

## 💡 Pro Tips

1. **Search Efficiently**
   - Use keywords from your meetings
   - Search by date range
   - Filter by participants

2. **Generate Better Summaries**
   - Ensure clear audio during meetings
   - Identify speakers at the start
   - Avoid background noise

3. **Use the Agent**
   - Ask specific questions
   - Reference meeting dates
   - Ask for action items

4. **Organize Meetings**
   - Use tags to categorize meetings
   - Add notes during the meeting
   - Mark important decisions

---

## 🎯 Common Workflows

### Workflow 1: Capture a Meeting
```
Join Meeting → Bot Joins → Transcription Starts → 
Meeting Ends → Speaker Names Enriched → 
Notes Generated → Results in Documents
```

### Workflow 2: Search for Information
```
Go to Knowledge Graph → Search "topic" → 
View Related Meetings → Click Meeting → 
See Full Transcript
```

### Workflow 3: Extract Action Items
```
Open Meeting → Click "Summary" → 
View Action Items → Assign to Team →
Get Email Reminder
```

---

## 📱 Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `/` | Focus search |
| `Cmd/Ctrl + K` | Command palette |
| `Cmd/Ctrl + Enter` | Submit in chat |
| `Escape` | Close modals |

---

## 📊 Understanding Your Data

### Meeting Transcript
- **Speaker Names**: Real names from Teams, or "Speaker" for other platforms
- **Timestamps**: When each person spoke (synchronized with recording)
- **Segments**: Individual speech turns by each speaker

### Summary
- Auto-generated highlights and key points
- Action items with owners
- Decisions and discussions

### Knowledge Graph
- **Entities**: People, topics, projects mentioned
- **Relationships**: Connections between entities
- **Context**: How information appears across meetings

---

## 🔄 Real-Time Updates

The UI updates automatically for:
- Transcripts (as meeting progresses)
- Speaker changes (in real-time)
- Meeting status (joining → transcribing → completed)
- Notes generation (when meeting ends)

**Tip**: You don't need to refresh—updates appear automatically!

---

## ⚠️ Important Notes

### Data Privacy
- All data is encrypted in transit
- Stored securely in our database
- Only you and authorized team members can access
- Consent required for all operations

### Recording Quality
- Best results with:
  - Clear audio
  - Minimal background noise
  - Stable internet connection
  - 30+ minute meetings (for better context)

### Limitations
- Transcription accuracy: 95%+ (varies by audio quality)
- Speaker enrichment: Teams meetings only
- Processing time: ~1 minute per 10 minutes of meeting

---

## 📞 Get Help

**In the App**:
- Click **"?"** in bottom right for contextual help
- Use **"Settings"** for configuration help
- Check **"About"** for version and support info

**Online**:
- GitHub Issues: Report bugs
- Discord Community: Get support
- Email: support@vexa.ai

---

## 🎓 Learn More

**Video Tutorials**:
- [Getting Started (2 min)](https://docs.vexa.ai)
- [Using the Knowledge Graph (5 min)](https://docs.vexa.ai)
- [Agent Chat Tips (3 min)](https://docs.vexa.ai)

**Documentation**:
- [Full User Guide](https://docs.vexa.ai)
- [API Reference](https://docs.vexa.ai/api)
- [FAQ](https://docs.vexa.ai/faq)

---

**Last Updated**: 2026-08-24  
**Version**: Enterprise Brain v0.12.x
