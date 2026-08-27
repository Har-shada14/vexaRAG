# Vexa Enterprise Brain — Quick Reference

## 🎯 At a Glance

| Feature | What It Does | Platform Support |
|---------|-------------|-----------------|
| **Meeting Capture** | Records audio, video, and transcripts | Teams, Meet, Zoom, Jitsi |
| **Transcription** | Converts speech to text in real-time | All platforms |
| **Speaker Enrichment** | Shows real speaker names instead of "Speaker" | Teams only* |
| **Notes Generation** | Auto-generates summaries and action items | All platforms |
| **Knowledge Graph** | Searchable map of all meeting information | All platforms |
| **Agent Chat** | AI assistant to answer questions | All platforms |
| **Email Delivery** | Sends notes to meeting attendees | All platforms |
| **Recordings** | Stores and plays back meeting video | All platforms |

*Other platforms use STT-based speaker attribution

---

## 📍 Navigation Guide

```
Terminal Home
├── 📝 Documents → View captured meetings with full details
├── 🌐 Knowledge Graph → Search and explore connected information
├── 💬 Agent Chat → Ask questions about meetings
├── ⚙️ Settings → Configure preferences and integrations
├── 👤 Profile → Manage account and permissions
└── 📞 Help → Get support and documentation
```

---

## 🚀 Quick Actions

### Start Capturing
```
Click "+ New Meeting" → Paste link → Click "Join" → Done!
```

### Find Information
```
Go to Knowledge Graph → Type search term → Click result
```

### Ask AI Assistant
```
Open Agent Chat → Type question → Get answer with sources
```

### View Meeting Details
```
Documents → Click meeting → See transcript, summary, notes
```

### Change Settings
```
Click ⚙️ Settings → Select category → Update preferences
```

---

## 🔑 Key Concepts

### Meeting States
```
JOINING → TRANSCRIBING → COMPLETED → PROCESSED
   ↓          ↓             ↓          ↓
 Bot joins  Transcript   Notes gen.  Ready to view
 meeting    in progress   Email sent  in Documents
```

### Transcript Components
- **Speaker**: Person who spoke (name from Teams, or "Speaker")
- **Timestamp**: When they spoke (MM:SS from meeting start)
- **Text**: What they said
- **Segment**: One continuous speech turn

### Knowledge Graph Elements
- **Entities**: People, topics, projects, dates
- **Relationships**: How entities connect
- **Context**: Which meetings mention which entities
- **Search**: Find entities across all meetings

### Agent Chat Features
- **Question Answering**: "What was discussed about X?"
- **Source Citations**: See which meetings mentioned it
- **Context Awareness**: Understands meeting timelines
- **Action Extraction**: Identifies action items and owners

---

## 🎨 UI Sections

### Documents Tab
```
Search Bar → Filter → List of Meetings
         ↓
    Click Meeting
         ↓
  Transcript, Summary, Notes, Recording, Participants
```

### Knowledge Graph Tab
```
Search Box → Results List → Graph Visualization
    ↓              ↓              ↓
  Enter term   See entities   Explore connections
              and links
```

### Agent Chat Tab
```
Message Input → Send → Agent Response
     ↑                        ↓
  Click samples          Shows sources
```

### Settings Tab
```
Profile → Notifications → Integrations → Advanced
  ↓           ↓              ↓            ↓
Account   Alerts & News  Connect apps  Experimental
  info     preferences     Features
```

---

## ⌨️ Keyboard Tips

| Want to? | Do this |
|----------|---------|
| Search anything | Press `/` or `Cmd/Ctrl+K` |
| Submit in chat | Press `Cmd/Ctrl+Enter` |
| Close any popup | Press `Escape` |
| Go back | Press `Backspace` or click back button |
| View help | Press `?` or click Help icon |

---

## 📊 Data You'll See

### In Transcript
```
Harshada Pohane: [00:15] Good morning everyone
Nisha Aglave: [00:28] Hi, let's start with the agenda
...
```

### In Summary
```
✓ Key Decisions:
  - Approved Q3 budget: $500K
  - Launch date: September 1st

✓ Action Items:
  - John: Complete API migration (Due: Aug 30)
  - Sarah: Prepare presentation (Due: Aug 28)
```

### In Knowledge Graph
```
Entity: "Q3 Budget"
├── Type: Financial Decision
├── Mentioned in: [Meeting 1, Meeting 3, Meeting 5]
├── Related: [Q3 Planning, Resource Allocation]
└── Latest: Updated in Meeting 5 (2026-08-24)
```

---

## ✅ Checklist for Each Meeting

- [ ] Meeting captured and transcribed
- [ ] Speaker names enriched (if Teams)
- [ ] Summary generated
- [ ] Action items identified
- [ ] Notes sent via email
- [ ] Available in Documents
- [ ] Indexed in Knowledge Graph
- [ ] Searchable via Agent Chat

---

## 🔐 Permissions Explained

### What We Request
- **Calls.ReadTranscripts** — Read official Teams meeting transcripts
- **User.Read** — Access your profile information
- **Mail.Send** — Send meeting notes to attendees

### Why We Need Them
- **Read Transcripts** → Get real speaker names instead of "Speaker"
- **User.Read** → Know who you are and your organization
- **Mail.Send** → Email notes directly to meeting attendees

### You Can Revoke Anytime
- Go to Settings → Integrations → Disconnect Microsoft 365
- Revoke in your Azure AD account page
- Changes take effect immediately

---

## 🆘 Quick Fixes

| Problem | Solution |
|---------|----------|
| No transcript | Check internet, wait 30s, refresh |
| Speaker names missing | Normal for non-Teams, Teams shows real names |
| Empty Knowledge Graph | Wait for meetings to complete and index |
| Notes not in email | Check settings, enable email delivery |
| Chat not responding | Check internet, try different question |
| Slow performance | Clear browser cache, try incognito mode |

---

## 📈 Tips for Best Results

✓ **Clear Audio** → Better transcription accuracy  
✓ **Name Yourself** → So we know who is who  
✓ **Complete Meetings** → Data process after meeting ends  
✓ **Use Search** → Knowledge Graph learns from usage  
✓ **Ask Specific Questions** → Agent gives better answers  
✓ **Review Transcripts** → Correct any errors in settings  

---

## 🔄 How It Works (Overview)

```
You join meeting with Vexa bot
        ↓
   Vexa captures audio
        ↓
  Real-time transcription
        ↓
  Speaker identification
        ↓
  Meeting completes
        ↓
  Teams speaker enrichment*
        ↓
  AI summary generation
        ↓
  Email notes to attendees
        ↓
  Index in knowledge graph
        ↓
  Results appear in Documents
        ↓
  You can search and ask questions

*Teams meetings only
```

---

## 💡 Common Questions

**Q: When does speaker enrichment happen?**  
A: When the meeting ends. Real names appear within 30 seconds for Teams meetings.

**Q: Can I edit speaker names?**  
A: Yes, click the speaker name in transcript to edit. Changes are saved locally.

**Q: How long are recordings kept?**  
A: Based on your organization's retention policy (default: 90 days).

**Q: Can I export meetings?**  
A: Yes. Click export in Documents to download transcript, summary, or recording.

**Q: Is my data private?**  
A: All data is encrypted and only accessible to authorized users.

**Q: How accurate is transcription?**  
A: 95%+ accuracy for clear audio. Quality depends on meeting conditions.

**Q: Can I use Vexa without Microsoft 365?**  
A: Yes, but speaker enrichment only works with Teams meetings.

---

## 📚 Resources

| Resource | Where to Find |
|----------|--------------|
| Full Documentation | Click "Help" → "Full Docs" |
| Video Tutorials | Click "Help" → "Videos" |
| API Reference | `/api/docs` in developer tools |
| Report Bug | "Help" → "Report Issue" |
| Feature Request | GitHub Issues page |
| Get Support | support@vexa.ai or Discord |

---

## 📅 Version & Updates

**Current Version**: v0.12.x (Enterprise Brain)  
**Last Updated**: 2026-08-24  
**Status**: Stable with active development

**Recent Updates**:
- ✨ Teams speaker enrichment (real names)
- 🎯 Enhanced Knowledge Graph search
- 💬 Improved Agent Chat accuracy
- 📧 Better email formatting for notes

---

## 🎯 Pro Tips

1. **Search Tips**
   - Use quotes: `"exact phrase"`
   - Use AND/OR: `budget AND approval`
   - Use date: `August 2026`

2. **Meeting Tips**
   - Mute bot until ready for transcription
   - Introduce yourself at start
   - Wait 30 seconds after meeting ends before closing

3. **Chat Tips**
   - Be specific: "What budget was approved in the Q3 meeting?"
   - Reference dates: "In the August 24 meeting..."
   - Ask follow-ups: Chat remembers context

4. **Search Tips**
   - Start broad, then narrow down
   - Use Knowledge Graph for exploration
   - Combine search with filters

---

**Questions?** Click the **Help (?)** button in the bottom right corner.
