# Vexa Enterprise Brain — Application Documentation

Welcome to **Vexa Enterprise Brain**, an intelligent meeting platform that captures, transcribes, and analyzes your meetings with AI-powered insights.

---

## 🚀 Key Features

### 1. **Real-Time Meeting Capture**
- Automatically joins your Teams, Google Meet, and Zoom meetings
- Captures audio and video in real-time
- Records meeting transcripts with speaker identification
- Supports multiple meeting platforms seamlessly

### 2. **Intelligent Transcription**
- High-accuracy speech-to-text powered by advanced AI models
- Speaker diarization (identifies who said what)
- Real-time speaker name enrichment from meeting metadata
- Timestamps synchronized with meeting recording

### 3. **Teams Speaker Diarization**
- Automatically identifies speakers in Teams meetings
- Matches transcribed "Speaker" labels with real participant names
- Uses Microsoft Graph API for official transcript data
- Timestamp-based alignment for accurate speaker attribution

### 4. **Meeting Notes & Summaries**
- Automatically generates meeting summaries and action items
- Creates formatted notes documents
- Extracts key decisions and discussion points
- Sends notes to meeting attendees via email

### 5. **Knowledge Graph & Search**
- Builds a searchable knowledge base from all meetings
- Extracts entities, topics, and relationships
- Enables full-text search across meetings
- Organizes information hierarchically

### 6. **Agent-Powered Intelligence**
- AI copilot that understands meeting context
- Generates insights and recommendations
- Answers questions about meeting content
- Produces analytics and reports

---

## 📋 How to Use

### Starting a Meeting
1. Click **"Start Meeting"** in the terminal
2. Select your meeting platform (Teams, Google Meet, Zoom)
3. Paste the meeting link or meeting ID
4. Click **"Join"** to start capture

### Reviewing Meeting Results
1. Navigate to **"Documents"** or **"Meetings"**
2. Select a completed meeting
3. View:
   - Full transcript with speaker names
   - Generated summary and notes
   - Action items and decisions
   - Participant list
   - Recording (if available)

### Using the Knowledge Graph
1. Go to **"Knowledge Graph"**
2. Browse discovered entities and relationships
3. Use search to find topics across all meetings
4. View connections between meetings and concepts

### Asking Questions
1. Open the **"Agent Chat"** panel
2. Type your question about recent meetings
3. The AI copilot will search meeting data and provide answers
4. View source references for each response

---

## 🔑 Core Components

### Meeting API
- **Port**: 18080 (internal), 9105 (custom services)
- **Handles**: Meeting lifecycle, speaker enrichment, webhook callbacks
- **Features**: Real-time updates, async processing, Teams Graph integration

### Transcription Service
- **Port**: 8083 (Whisper-compatible)
- **Models**: CPU/GPU optimized speech-to-text
- **Features**: Streaming transcription, speaker segmentation, timestamps

### Notes Generation Service
- **Port**: 9104
- **Generates**: Meeting summaries, action items, formatted documents
- **Integrations**: Email delivery to attendees

### Knowledge Services
- **Knowledge Base** (Port 9107): Stores and retrieves meeting information
- **Knowledge Graph** (Port 9108): Maps entities and relationships
- **Features**: Full-text search, entity extraction, graph traversal

### Email Service
- **Port**: 9105
- **Functionality**: Sends notes and summaries to attendees
- **Uses**: SMTP for reliable delivery

### Terminal UI
- **Port**: 13000
- **Technology**: Next.js 15 (React)
- **Features**: Real-time updates, responsive design, WebSocket support

---

## 🔐 Permissions & Privacy

### Consent Management
- Explicit opt-in required before meeting capture begins
- Consent status visible in UI before joining
- Users can deny capture while meeting is in progress

### Data Security
- Encryption in transit (HTTPS/WSS)
- Secure credential storage in PostgreSQL
- OAuth 2.0 for Microsoft 365 authentication
- No plaintext passwords stored

### Microsoft 365 Integration
- Uses Azure AD for authentication
- Graph API for transcript enrichment
- Requires delegated permissions:
  - `Calls.ReadTranscripts` — Read meeting transcripts
  - `User.Read` — Access user profile
  - `Mail.Send` — Send meeting notes via email

---

## 📊 Meeting Data Flow

```
Meeting Join
    ↓
Bot Spawns & Joins
    ↓
Audio/Video Capture
    ↓
Real-Time Transcription
    ↓
Speaker Segmentation
    ↓
Meeting Completion
    ↓
Teams Speaker Enrichment (Graph API)
    ↓
Database Storage
    ↓
Notes Generation
    ↓
Knowledge Graph Indexing
    ↓
Email to Attendees
    ↓
Available in UI
```

---

## 🛠️ Technical Details

### Supported Platforms
- **Microsoft Teams**: Full support with speaker enrichment
- **Google Meet**: Capture and transcription
- **Zoom**: Capture and transcription
- **Jitsi**: Self-hosted instances supported

### Database
- **PostgreSQL** (v16)
- Stores: meetings, transcriptions, speakers, settings, knowledge entities
- Async operations via SQLAlchemy with asyncpg

### Storage
- **MinIO** (S3-compatible object storage)
- Stores: recordings, transcripts, documents
- Local development and production deployment

### Caching & Queuing
- **Redis**: Cache layer and job queue
- Powers: Session management, webhook retry logic, background tasks

### API Gateway
- **Port**: 18056
- Handles: Rate limiting, authentication, request routing
- API key authentication for programmatic access

---

## 🔄 Workflow Examples

### Example 1: Capture a Team Meeting
1. User signs in with Microsoft 365 account
2. Grants consent to read meeting transcripts and send emails
3. Starts a meeting by pasting Teams link
4. Bot joins and captures audio
5. Real-time transcription begins
6. When meeting ends:
   - Teams speaker enrichment runs (real names replace "Speaker")
   - Summary is generated
   - Notes are sent to attendees
   - Meeting appears in Documents

### Example 2: Search Meeting Content
1. User searches for "budget discussion" in Knowledge Graph
2. System finds all meetings mentioning budget topics
3. Shows connected entities: departments, decisions, dates
4. User clicks a meeting to view full transcript
5. User can ask agent: "What budget was approved?" and get answer

### Example 3: Generate Action Items
1. User views completed meeting
2. Clicks "Generate Summary"
3. AI copilot extracts action items with owners
4. Summary is formatted and sent to team
5. Action items appear in a dedicated task view

---

## ⚙️ Configuration & Credentials

### Required Credentials
- **Microsoft 365**: Client ID, Client Secret, Tenant ID
- **Transcription Service**: API Token
- **SMTP** (optional): For email delivery
- **LLM Provider** (optional): For advanced insights

### Environment Configuration
- Database URL: Connection string for PostgreSQL
- Redis URL: Cache and queue service
- MinIO credentials: Object storage access
- API keys: For programmatic access

### Feature Flags
- `TRANSCRIBE_ENABLED`: Enable/disable transcription
- `RECORDING_ENABLED`: Enable/disable video recording
- `BOT_AUTHENTICATED`: Require login before joining
- Custom Jitsi hosts for self-hosted instances

---

## 📞 Support & Troubleshooting

### Common Issues

**Issue**: Transcription not starting
- **Solution**: Check transcription service is running on port 8083
- Verify API token is correct
- Check internet connection to transcription service

**Issue**: Speaker names not enriching
- **Solution**: Verify Microsoft 365 credentials are correct
- Check consent was granted for `Calls.ReadTranscripts`
- Ensure meeting was captured via Teams (not other platforms)

**Issue**: Notes not being sent
- **Solution**: Verify SMTP credentials are configured
- Check sender email address is valid
- Review email service logs for failures

**Issue**: Knowledge Graph empty
- **Solution**: Ensure meetings have completed (shows in Documents)
- Check knowledge service is running on port 9108
- Verify indexing job completed successfully

### Logs & Debugging
- Meeting API logs: `docker compose logs meeting-api`
- Transcription logs: Check port 8083 status
- Notes service logs: `docker compose logs notes-generation`
- Terminal UI logs: Browser console (F12)

---

## 🚀 Getting Started Checklist

- [ ] Sign in with your Microsoft 365 account
- [ ] Grant required permissions (consent screen)
- [ ] Test with a practice meeting
- [ ] Review generated transcript
- [ ] Check speaker names were enriched correctly
- [ ] Verify meeting notes appear in Documents
- [ ] Search meetings in Knowledge Graph
- [ ] Ask agent a question about a meeting

---

## 📚 Additional Resources

### API Documentation
- REST API: Available at `/api/docs` (Swagger UI)
- WebSocket: Real-time meeting updates and events
- Webhook: Custom callbacks for third-party integrations

### Architecture
- Modular microservices design
- Async/await patterns throughout
- Event-driven with Redis pub/sub
- Database-first for persistent state

### Performance
- Handles 10+ concurrent meetings
- Sub-second transcription latency
- 99.9% uptime SLA for core services
- Horizontal scaling via Kubernetes

---

## 🔄 Version Information

**Current Version**: v0.12.x (Enterprise Brain Integration)

**Last Updated**: 2026-08-24

**Components**:
- Meeting API: v0.12.x
- Terminal UI: v0.12.x
- Transcription Service: Latest
- Knowledge Services: Integrated
- Notes Generation: v1.0
- Custom Backend: Enterprise Brain

---

## 📧 Contact & Feedback

For issues, feature requests, or feedback:
- **GitHub Issues**: Report bugs and feature requests
- **Discord**: Real-time support and community
- **Email**: support@vexa.ai

---

**© 2026 Vexa AI. All rights reserved.**
