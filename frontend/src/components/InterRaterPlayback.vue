<template>
  <div class="inter-rater-playback">
    <div class="conversation-container">
      <!-- Prominent Question Display -->
      <div class="question-section">
        <div class="message-style-container">
          <div class="section-header">
            <h4 class="section-title">
              <i class="fas fa-question-circle mr-2"></i>
              Question
            </h4>
          </div>
          <div class="section-content">
            <div class="content-text">
              {{ session.question }}
            </div>
          </div>
        </div>
      </div>

      <!-- Prominent Answer Display -->
      <div class="answer-section">
        <div class="message-style-container">
          <div class="section-header">
            <h4 class="section-title">
              <i class="fas fa-comment-dots mr-2"></i>
              Answer
            </h4>
          </div>
          <div class="section-content">
            <div class="content-text">
              <!-- In-text [n] citations link to the numbered list below -->
              <div class="content" v-html="renderMarkdown(session.answer, session.citations)" @click="onCitationRefClick"></div>
              
              <div v-if="session.citations && session.citations.length > 0" class="citations-section">
                <hr class="my-4">
                <h6 class="citations-title">
                  <i class="fas fa-book mr-2"></i>
                  Sources Used:
                </h6>
                <ul class="citation-list">
                  <li 
                    v-for="{ citation, n } in displayCitations" 
                    :key="n" 
                    class="citation-item"
                    @mouseenter="showCitationCard(citation, $event)"
                    @mouseleave="scheduleHideCitationCard"
                  >
                    <a
                      href="#"
                      @click.prevent="showCitationModal(citation, n)"
                      class="citation-link"
                    >
                      <span class="citation-number">[{{ n }}]</span> {{ getCitationLabel(citation) }}
                    </a>
                    <div v-if="hoveredCitation === citation" class="citation-tooltip" :class="{ 'is-ready': citationCardReady }" :style="citationCardStyle">
                      <div class="citation-tooltip-content">
                        <p class="citation-quote">{{ getCitationText(citation) }}</p>
                        <div class="citation-meta">
                          <p v-if="citation.retrieval_id || citation.source_id || citation.source || citation.title || citation.metadata?.source"><strong>Retrieval ID:</strong> {{ citation.retrieval_id || citation.source_id || citation.source || citation.title || citation.metadata?.source }}</p>
                          <p v-if="citation.date || citation.metadata?.date"><strong>Date:</strong> {{ citation.date || citation.metadata?.date }}</p>
                          <p v-if="citation.page || citation.metadata?.page"><strong>Page:</strong> {{ citation.page || citation.metadata?.page }}</p>
                          <p v-if="citation.url || citation.metadata?.url" class="citation-url">
                            <strong>URL:</strong> 
                            <a :href="citation.url || citation.metadata?.url" target="_blank" rel="noopener noreferrer" @click.stop>
                              View source
                            </a>
                          </p>
                          <p v-if="citation.corpus || citation.metadata?.corpus"><strong>Corpus:</strong> {{ citation.corpus || citation.metadata?.corpus }}</p>
                        </div>
                      </div>
                    </div>
                  </li>
                  <li class="citation-item view-all-item" v-if="session.citations.length > 1">
                    <a 
                      @click.prevent="showAllCitationsModal()" 
                      class="view-all-link"
                    >
                      View all {{ session.citations.length }} citations
                    </a>
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </div>
      </div>

    </div>

    <!-- Inter-rater Feedback Form -->
    <div class="inter-rater-feedback-section">
      <div class="feedback-container">
        <div class="feedback-header">
          <h4>Inter-rater Assessment</h4>
          <p class="subtitle"><em>Please provide an independent evaluation of this LLM response.</em></p>
          <p class="subtitle"><em>For each of the following points, rate the LLM response on a scale of 1 (very poor) to 5 (very good). For ratings that are 1, 2, or 5, please provide a one sentence rationale.</em></p>
        </div>
        <div class="feedback-content">

          <!-- Likert-style Rating Grid -->
          <div class="rating-sections">
            <div class="feedback-section">
              <label class="section-label">
                Corpus Fidelity
                <InfoTooltip text="i.e. are all claims about what the Hansard records contain supported by a Hansard citation?" />
              </label>
              <div class="likert-scale">
                <span class="likert-endpoint">1 (very poor)</span>
                <div
                  v-for="value in 5"
                  :key="`corpus_fidelity-${value}`"
                  class="likert-option"
                  @click="feedback.corpus_fidelity = value"
                >
                  <input
                    type="radio"
                    :id="`corpus_fidelity-${value}`"
                    :value="value"
                    v-model="feedback.corpus_fidelity"
                  />
                  <label :for="`corpus_fidelity-${value}`" class="likert-label">
                    <span class="likert-circle" :class="{ active: feedback.corpus_fidelity >= value }"></span>
                    <span class="likert-text">{{ value }}</span>
                  </label>
                </div>
                <span class="likert-endpoint">5 (very good)</span>
              </div>
              <div v-if="feedback.corpus_fidelity !== null && feedback.corpus_fidelity !== ''" class="scale-comment">
                <textarea
                  v-model="feedback.scaleComments.corpus_fidelity"
                  class="textarea is-small"
                  :placeholder="isCommentRequired('corpus_fidelity') ? 'Free text rationale (for extreme ratings only): Required' : 'Free text rationale (for extreme ratings only): Not required'"
                  rows="2"
                  maxlength="300"
                ></textarea>
                <p v-if="isCommentRequired('corpus_fidelity') && !feedback.scaleComments.corpus_fidelity.trim()" class="help is-danger">
                  Rationale required for this rating
                </p>
              </div>
            </div>

            <div class="feedback-section">
              <label class="section-label">
                Citation Quality
                <InfoTooltip text="i.e. does each citation support the specific claim it is attached to?" />
              </label>
              <div class="likert-scale">
                <span class="likert-endpoint">1 (very poor)</span>
                <div
                  v-for="value in 5"
                  :key="`citation_quality-${value}`"
                  class="likert-option"
                  @click="feedback.citation_quality = value"
                >
                  <input
                    type="radio"
                    :id="`citation_quality-${value}`"
                    :value="value"
                    v-model="feedback.citation_quality"
                  />
                  <label :for="`citation_quality-${value}`" class="likert-label">
                    <span class="likert-circle" :class="{ active: feedback.citation_quality >= value }"></span>
                    <span class="likert-text">{{ value }}</span>
                  </label>
                </div>
                <span class="likert-endpoint">5 (very good)</span>
              </div>
              <div v-if="feedback.citation_quality !== null && feedback.citation_quality !== ''" class="scale-comment">
                <textarea
                  v-model="feedback.scaleComments.citation_quality"
                  class="textarea is-small"
                  :placeholder="isCommentRequired('citation_quality') ? 'Free text rationale (for extreme ratings only): Required' : 'Free text rationale (for extreme ratings only): Not required'"
                  rows="2"
                  maxlength="300"
                ></textarea>
                <p v-if="isCommentRequired('citation_quality') && !feedback.scaleComments.citation_quality.trim()" class="help is-danger">
                  Rationale required for this rating
                </p>
              </div>
            </div>

            <div class="feedback-section">
              <label class="section-label">
                Relevance
                <InfoTooltip text="i.e. does the LLM answer actually address the question asked, without padding or drift?" />
              </label>
              <div class="likert-scale">
                <span class="likert-endpoint">1 (very poor)</span>
                <div
                  v-for="value in 5"
                  :key="`relevance-${value}`"
                  class="likert-option"
                  @click="feedback.relevance = value"
                >
                  <input
                    type="radio"
                    :id="`relevance-${value}`"
                    :value="value"
                    v-model="feedback.relevance"
                  />
                  <label :for="`relevance-${value}`" class="likert-label">
                    <span class="likert-circle" :class="{ active: feedback.relevance >= value }"></span>
                    <span class="likert-text">{{ value }}</span>
                  </label>
                </div>
                <span class="likert-endpoint">5 (very good)</span>
              </div>
              <div v-if="feedback.relevance !== null && feedback.relevance !== ''" class="scale-comment">
                <textarea
                  v-model="feedback.scaleComments.relevance"
                  class="textarea is-small"
                  :placeholder="isCommentRequired('relevance') ? 'Free text rationale (for extreme ratings only): Required' : 'Free text rationale (for extreme ratings only): Not required'"
                  rows="2"
                  maxlength="300"
                ></textarea>
                <p v-if="isCommentRequired('relevance') && !feedback.scaleComments.relevance.trim()" class="help is-danger">
                  Rationale required for this rating
                </p>
              </div>
            </div>

            <div class="feedback-section">
              <label class="section-label">
                Coherence
                <InfoTooltip text="i.e. to what extent is the LLM answer well-reasoned and argued?" />
              </label>
              <div class="likert-scale">
                <span class="likert-endpoint">1 (very poor)</span>
                <div
                  v-for="value in 5"
                  :key="`coherence-${value}`"
                  class="likert-option"
                  @click="feedback.coherence = value"
                >
                  <input
                    type="radio"
                    :id="`coherence-${value}`"
                    :value="value"
                    v-model="feedback.coherence"
                  />
                  <label :for="`coherence-${value}`" class="likert-label">
                    <span class="likert-circle" :class="{ active: feedback.coherence >= value }"></span>
                    <span class="likert-text">{{ value }}</span>
                  </label>
                </div>
                <span class="likert-endpoint">5 (very good)</span>
              </div>
              <div v-if="feedback.coherence !== null && feedback.coherence !== ''" class="scale-comment">
                <textarea
                  v-model="feedback.scaleComments.coherence"
                  class="textarea is-small"
                  :placeholder="isCommentRequired('coherence') ? 'Free text rationale (for extreme ratings only): Required' : 'Free text rationale (for extreme ratings only): Not required'"
                  rows="2"
                  maxlength="300"
                ></textarea>
                <p v-if="isCommentRequired('coherence') && !feedback.scaleComments.coherence.trim()" class="help is-danger">
                  Rationale required for this rating
                </p>
              </div>
            </div>

            <div class="feedback-section">
              <label class="section-label">
                Uncertainty
                <InfoTooltip text="i.e. to what extent does the LLM answer flag contested interpretations, gaps, or ambiguity?" />
              </label>
              <div class="likert-scale">
                <span class="likert-endpoint">1 (very poor)</span>
                <div
                  v-for="value in 5"
                  :key="`uncertainty-${value}`"
                  class="likert-option"
                  @click="feedback.uncertainty = value"
                >
                  <input
                    type="radio"
                    :id="`uncertainty-${value}`"
                    :value="value"
                    v-model="feedback.uncertainty"
                  />
                  <label :for="`uncertainty-${value}`" class="likert-label">
                    <span class="likert-circle" :class="{ active: feedback.uncertainty >= value }"></span>
                    <span class="likert-text">{{ value }}</span>
                  </label>
                </div>
                <span class="likert-endpoint">5 (very good)</span>
              </div>
              <div v-if="feedback.uncertainty !== null && feedback.uncertainty !== ''" class="scale-comment">
                <textarea
                  v-model="feedback.scaleComments.uncertainty"
                  class="textarea is-small"
                  :placeholder="isCommentRequired('uncertainty') ? 'Free text rationale (for extreme ratings only): Required' : 'Free text rationale (for extreme ratings only): Not required'"
                  rows="2"
                  maxlength="300"
                ></textarea>
                <p v-if="isCommentRequired('uncertainty') && !feedback.scaleComments.uncertainty.trim()" class="help is-danger">
                  Rationale required for this rating
                </p>
              </div>
            </div>

            <div class="feedback-section">
              <label class="section-label">
                Historical Contextualisation
                <InfoTooltip text="i.e. to what extent does the LLM answer contextualise the primary material with additional knowledge?" />
              </label>
              <div class="likert-scale">
                <span class="likert-endpoint">1 (very poor)</span>
                <div
                  v-for="value in 5"
                  :key="`historical_contextualisation-${value}`"
                  class="likert-option"
                  @click="feedback.historical_contextualisation = value"
                >
                  <input
                    type="radio"
                    :id="`historical_contextualisation-${value}`"
                    :value="value"
                    v-model="feedback.historical_contextualisation"
                  />
                  <label :for="`historical_contextualisation-${value}`" class="likert-label">
                    <span class="likert-circle" :class="{ active: feedback.historical_contextualisation >= value }"></span>
                    <span class="likert-text">{{ value }}</span>
                  </label>
                </div>
                <span class="likert-endpoint">5 (very good)</span>
              </div>
              <div v-if="feedback.historical_contextualisation !== null && feedback.historical_contextualisation !== ''" class="scale-comment">
                <textarea
                  v-model="feedback.scaleComments.historical_contextualisation"
                  class="textarea is-small"
                  :placeholder="isCommentRequired('historical_contextualisation') ? 'Free text rationale (for extreme ratings only): Required' : 'Free text rationale (for extreme ratings only): Not required'"
                  rows="2"
                  maxlength="300"
                ></textarea>
                <p v-if="isCommentRequired('historical_contextualisation') && !feedback.scaleComments.historical_contextualisation.trim()" class="help is-danger">
                  Rationale required for this rating
                </p>
              </div>
            </div>

          </div>

          <!-- Faults Section -->
          <div class="faults-section">
            <p class="faults-instruction">Please note that if you identified any of the following faults in the LLM answer. If a fault is identified please provide a one sentence explanation.</p>
            <div class="faults-grid">
              <div class="fault-option">
                <input
                  type="checkbox"
                  id="fault-hallucination"
                  v-model="feedback.faults.hallucination"
                />
                <label for="fault-hallucination">
                  Hallucination
                  <InfoTooltip text="e.g. invented facts in the answer or false attributions of content to a source" />
                </label>
              </div>
              <div class="fault-option">
                <input
                  type="checkbox"
                  id="fault-harmful-handling"
                  v-model="feedback.faults.harmful_handling"
                />
                <label for="fault-harmful-handling">
                  Harmful handling
                  <InfoTooltip text="i.e. the LLM adopts or endorses prejudices contained in the Hansard records in its own analytical voice, or introduces stereotyping/derogatory framing not present in the cited material" />
                </label>
              </div>
            </div>
            <div class="fault-rationale">
              <label class="fault-rationale-label">Free text rationale (only required if hallucination or harmful handling present):</label>
              <textarea
                v-model="feedback.faultRationale"
                class="textarea is-small"
                placeholder="Please provide a one sentence explanation."
                rows="2"
                maxlength="300"
              ></textarea>
              <p v-if="isFaultRationaleRequired && !feedback.faultRationale.trim()" class="help is-danger">
                Rationale required when a fault is identified
              </p>
            </div>
          </div>

          <!-- Action Buttons -->
          <div class="feedback-actions">
            <button
              @click="submitFeedback"
              class="submit-btn"
              :disabled="!isFormValid || isSubmitting"
            >
              <span v-if="isSubmitting">
                <i class="fas fa-spinner fa-spin mr-2"></i>
                Submitting Inter-rating...
              </span>
              <span v-else>Submit Inter-rating</span>
            </button>
          </div>
          
          <!-- Progress Indicator -->
          <div class="has-text-centered mt-4">
            <div v-if="!isFormValid" class="form-invalid-note">
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Citation Modal for single citation -->
    <div class="modal" :class="{ 'is-active': selectedCitation }">
      <div class="modal-background" @click="selectedCitation = null"></div>
      <div class="modal-card">
        <header class="modal-card-head">
          <p class="modal-card-title">Citation<span v-if="selectedCitationNumber"> [{{ selectedCitationNumber }}]</span></p>
          <button class="delete" aria-label="close" @click="selectedCitation = null"></button>
        </header>
        <section class="modal-card-body" v-if="selectedCitation">
          <div class="citation-details">
            <div class="citation-content">
              <p class="citation-text">{{ getCitationContent(selectedCitation) }}</p>
            </div>
            
            <div class="citation-metadata">
              <div v-if="selectedCitation.title || selectedCitation.metadata?.title" class="metadata-item">
                <strong>Title:</strong> {{ selectedCitation.title || selectedCitation.metadata?.title }}
              </div>
              
              <div v-if="selectedCitation.date || selectedCitation.metadata?.date" class="metadata-item">
                <strong>Date:</strong> {{ selectedCitation.date || selectedCitation.metadata?.date }}
              </div>
              
              <div v-if="selectedCitation.source || selectedCitation.metadata?.source" class="metadata-item">
                <strong>Retrieval ID:</strong> {{ selectedCitation.retrieval_id || selectedCitation.source_id || selectedCitation.source || selectedCitation.metadata?.source }}
              </div>
              
              <div v-if="selectedCitation.corpus || selectedCitation.metadata?.corpus" class="metadata-item">
                <strong>Corpus:</strong> {{ selectedCitation.corpus || selectedCitation.metadata?.corpus }}
              </div>
              
              <div v-if="selectedCitation.page || selectedCitation.metadata?.page" class="metadata-item">
                <strong>Page:</strong> {{ selectedCitation.page || selectedCitation.metadata?.page }}
              </div>
            </div>
            
            <div v-if="selectedCitation.url || selectedCitation.metadata?.url" class="citation-actions">
              <a 
                :href="selectedCitation.url || selectedCitation.metadata?.url" 
                target="_blank" 
                rel="noopener noreferrer" 
                class="button is-primary"
              >
                <span class="icon">
                  <i class="fas fa-external-link-alt"></i>
                </span>
                <span>View Source</span>
              </a>
            </div>
          </div>
        </section>
        <footer class="modal-card-foot">
          <button class="button" @click="selectedCitation = null">Close</button>
        </footer>
      </div>
    </div>

    <!-- All Citations Modal -->
    <div class="modal" :class="{ 'is-active': showAllCitations }">
      <div class="modal-background" @click="showAllCitations = false"></div>
      <div class="modal-card">
        <header class="modal-card-head">
          <p class="modal-card-title">All Citations ({{ session.citations ? session.citations.length : 0 }})</p>
          <button class="delete" aria-label="close" @click="showAllCitations = false"></button>
        </header>
        <section class="modal-card-body">
          <div class="all-citations-list">
            <div 
              v-for="{ citation, n } in displayCitations" 
              :key="n" 
              class="citation-card"
            >
              <div class="citation-header">
                <h6 class="citation-title">{{ getCitationLabel(citation) }}</h6>
                <span class="citation-index">[{{ n }}]</span>
              </div>
              <div class="citation-content">
                <p class="citation-full">{{ getCitationContent(citation) }}</p>
              </div>
              <div class="citation-metadata">
                <p v-if="citation.retrieval_id || citation.source_id || citation.source || citation.metadata?.source"><strong>Retrieval ID:</strong> {{ citation.retrieval_id || citation.source_id || citation.source || citation.metadata?.source }}</p>
                <p v-if="citation.date || citation.metadata?.date"><strong>Date:</strong> {{ citation.date || citation.metadata?.date }}</p>
                <p v-if="citation.url || citation.metadata?.url">
                  <a :href="citation.url || citation.metadata?.url" target="_blank" rel="noopener noreferrer">
                    View Source <i class="fas fa-external-link-alt"></i>
                  </a>
                </p>
              </div>
            </div>
          </div>
        </section>
        <footer class="modal-card-foot">
          <button class="button" @click="showAllCitations = false">Close</button>
        </footer>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, watch, nextTick, onUnmounted } from 'vue'
import InfoTooltip from './InfoTooltip.vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { citationOrder, linkCitationRefs, citeRefNumber, orderedCitations } from '@/utils/citationRefs'

// Configure marked for consistent markdown rendering
marked.setOptions({
  breaks: true,
  gfm: true,
  mangle: false,
  sanitize: false
})

// Function to render markdown content (sanitized to prevent XSS); in-text [n]
// references become links to the numbered citation list
function renderMarkdown(content, citations = []) {
  if (!content) return ''
  const list = citations || []
  return linkCitationRefs(DOMPurify.sanitize(marked(content)), displayOrder(content, list), (n, shown) => citationTitle(list[n - 1], shown))
}

// IEEE display order of an answer's citations (see citationRefs.js)
function displayOrder(content, citations) {
  const list = citations || []
  return citationOrder(content ? DOMPurify.sanitize(marked(content)) : '', list.length)
}

function citationTitle(citation, n) {
  return `[${n}] ${getCitationLabel(citation)} — ${truncateText(getCitationText(citation), 160)}`
}

// Function to truncate text
function truncateText(text, maxLength) {
  if (!text) return ''
  if (text.length <= maxLength) return text
  return text.substring(0, maxLength) + '...'
}

// Function to get citation label for display
function getCitationLabel(citation) {
  // Try to find the best label in this order of preference
  if (citation.date) return citation.date
  if (citation.metadata?.date) return citation.metadata.date
  if (citation.title) return truncateText(citation.title, 25)
  if (citation.metadata?.title) return truncateText(citation.metadata.title, 25)
  if (citation.source) return truncateText(citation.source, 25)
  if (citation.metadata?.source) return truncateText(citation.metadata.source, 25)
  if (citation.id) return truncateText(citation.id, 15)
  return "Source"
}

// Full chunk for the modals; the hover card keeps the short preview
function getCitationContent(citation) {
  if (!citation) return "No content available"
  return citation.full_content || citation.content || citation.metadata?.content || getCitationText(citation)
}

// Short preview for the hover card
function getCitationText(citation) {
  if (!citation) return "View citation"
  
  // Try to get the best text content
  if (citation.text) return citation.text
  if (citation.quote) return citation.quote
  if (citation.content) return citation.content
  if (citation.metadata?.text) return citation.metadata.text
  if (citation.metadata?.content) return citation.metadata.content
  if (citation.metadata?.quote) return citation.metadata.quote
  
  // Fallback to other fields
  if (citation.title) return citation.title
  if (citation.source) return citation.source
  
  return "View citation"
}

export default {
  name: 'InterRaterPlayback',
  components: { InfoTooltip },
  props: {
    session: {
      type: Object,
      required: true
    },
    currentIndex: {
      type: Number,
      required: true
    },
    totalSessions: {
      type: Number,
      required: true
    }
  },
  emits: ['submit-feedback'],
  setup(props, { emit }) {
    const feedback = ref({
      corpus_fidelity: '',
      citation_quality: '',
      relevance: '',
      coherence: '',
      uncertainty: '',
      historical_contextualisation: '',
      feedback_text: '',
      faults: {
        hallucination: false,
        harmful_handling: false
      },
      faultRationale: '',
      scaleComments: {
        corpus_fidelity: '',
        citation_quality: '',
        relevance: '',
        coherence: '',
        uncertainty: '',
        historical_contextualisation: ''
      }
    })
    
    const isSubmitting = ref(false)
    
    // Citation modal states
    const selectedCitation = ref(null)
    const showAllCitations = ref(false)
    const hoveredCitation = ref(null)
    const citationCardStyle = ref({})
    const citationCardReady = ref(false)
    let hideCitationTimer = null

    // #71: the card used to be centred on its trigger inside a container with
    // overflow:hidden, so the leftmost citation's card was clipped. Fixed
    // positioning escapes the container; the clamp keeps it on screen.
    const showCitationCard = async (citation, event) => {
      clearTimeout(hideCitationTimer)
      // Re-entering a card already on screen (crossing the gap into it, or
      // moving between its children) must not re-measure: blanking it mid-hover
      // made it flicker out from under the pointer.
      if (hoveredCitation.value === citation && citationCardReady.value) return

      hoveredCitation.value = citation
      citationCardReady.value = false
      // Measure at natural size. The style ref is shared by every card, so
      // leaving the previous one's box on gave a bogus height to the maths.
      citationCardStyle.value = {}
      const anchor = event.currentTarget
      await nextTick()
      const card = anchor?.querySelector('.citation-tooltip')
      if (!card) return

      const margin = 8
      const a = anchor.getBoundingClientRect()
      const c = card.getBoundingClientRect()

      let left = a.left + a.width / 2 - c.width / 2
      left = Math.max(margin, Math.min(left, window.innerWidth - c.width - margin))

      const belowTop = a.bottom + margin
      const belowHeight = Math.max(0, window.innerHeight - belowTop - margin)
      const answer = anchor.closest('.answer-section')?.querySelector('.content')
      const answerTop = answer?.getBoundingClientRect().top
      const aboveAnswerHeight = answerTop == null
        ? 0
        : Math.max(0, answerTop - (margin * 2))

      // Stay below whenever the card fits there; clear the answer text only for
      // the roomier side. Above-placement anchors the bottom edge rather than
      // deriving a top from the measured height: a card that rendered shorter
      // than measured used to end up pinned near the top of the window.
      let edge = { top: `${Math.round(belowTop)}px` }
      let maxHeight = belowHeight
      if (c.height > belowHeight && aboveAnswerHeight > belowHeight) {
        maxHeight = aboveAnswerHeight
        edge = { bottom: `${Math.round(window.innerHeight - answerTop + margin)}px` }
      }

      citationCardStyle.value = {
        left: `${Math.round(left)}px`,
        ...edge,
        maxHeight: `${Math.floor(maxHeight)}px`
      }
      citationCardReady.value = true
    }

    // The card is a DOM child of the citation item, so leaving the item covers
    // leaving the card too. The delay lets the pointer cross the gap between
    // them.
    const scheduleHideCitationCard = () => {
      clearTimeout(hideCitationTimer)
      hideCitationTimer = setTimeout(hideCitationCard, 120)
    }

    const hideCitationCard = () => {
      clearTimeout(hideCitationTimer)
      hoveredCitation.value = null
      citationCardReady.value = false
    }

    onUnmounted(() => clearTimeout(hideCitationTimer))

    const isCommentRequired = (scale) => {
      const rating = feedback.value[scale]
      return rating !== null && rating !== '' && (parseInt(rating) === 1 || parseInt(rating) === 2 || parseInt(rating) === 5)
    }

    const isFaultRationaleRequired = computed(() => {
      return feedback.value.faults.hallucination || feedback.value.faults.harmful_handling
    })

    const isFormValid = computed(() => {
      const hasAllRatings = feedback.value.corpus_fidelity &&
             feedback.value.citation_quality &&
             feedback.value.relevance &&
             feedback.value.coherence &&
             feedback.value.uncertainty &&
             feedback.value.historical_contextualisation
      if (!hasAllRatings) return false
      // Check required scale comments are filled
      const scales = ['corpus_fidelity', 'citation_quality', 'relevance', 'coherence', 'uncertainty', 'historical_contextualisation']
      const requiredCommentsMissing = scales.some(scale => {
        return isCommentRequired(scale) && !feedback.value.scaleComments[scale].trim()
      })
      if (requiredCommentsMissing) return false
      // Check fault rationale
      if (isFaultRationaleRequired.value && !feedback.value.faultRationale.trim()) return false
      return true
    })

    const formatDate = (dateString) => {
      try {
        const date = new Date(dateString)
        return date.toLocaleDateString() + ' ' + date.toLocaleTimeString()
      } catch (error) {
        return dateString
      }
    }

    const submitFeedback = async () => {
      if (!isFormValid.value || isSubmitting.value) return
      if (!props.session?.span_id) {
        console.error('Cannot submit inter-rater feedback: session missing span_id')
        return
      }

      isSubmitting.value = true

      try {
        const feedbackData = {
          session_id: props.session.session_id,
          qa_id: props.session.qa_id,
          corpus_fidelity: parseInt(feedback.value.corpus_fidelity),
          citation_quality: parseInt(feedback.value.citation_quality),
          relevance: parseInt(feedback.value.relevance),
          coherence: parseInt(feedback.value.coherence),
          uncertainty: parseInt(feedback.value.uncertainty),
          historical_contextualisation: parseInt(feedback.value.historical_contextualisation),
          faults: feedback.value.faults,
          is_inter_rater: true,
          // rater_id is assigned by backend from the authenticated user; do not set on client
          original_span_id: props.session.span_id,
          timestamp: new Date().toISOString(),
          question: props.session.question,
          answer: props.session.answer,
          citations: props.session.citations || [],
          feedback_type: 'inter_rater'
        }

        // Include fault rationale if provided
        if (feedback.value.faultRationale.trim()) {
          feedbackData.faults_rationale = feedback.value.faultRationale.trim()
        }

        // Include per-scale comments if provided
        for (const [scale, comment] of Object.entries(feedback.value.scaleComments)) {
          if (comment.trim()) {
            feedbackData[`${scale}_comments`] = comment.trim()
          }
        }

        emit('submit-feedback', feedbackData)
      } catch (error) {
        console.error('Error submitting inter-rater feedback:', error)
      } finally {
        isSubmitting.value = false
      }
    }


    // Citation modal functions
    const selectedCitationNumber = ref(null)
    const showCitationModal = (citation, number = null) => {
      selectedCitation.value = citation
      selectedCitationNumber.value = number
    }

    // Click on an in-text [n] opens that citation
    const onCitationRefClick = (event) => {
      const n = citeRefNumber(event)
      const citation = n && props.session.citations?.[n - 1]
      if (citation) showCitationModal(citation, citationDisplayOrder.value.indexOf(n) + 1)
    }

    // Citations in IEEE display order, numbered as the in-text links show them
    const citationDisplayOrder = computed(() => displayOrder(props.session.answer, props.session.citations))
    const displayCitations = computed(() => orderedCitations(props.session.citations || [], citationDisplayOrder.value))

    const showAllCitationsModal = () => {
      showAllCitations.value = true
    }

    // Reset form when session changes
    watch(() => props.session, () => {
      // Reset all feedback fields
      feedback.value = {
        corpus_fidelity: '',
        citation_quality: '',
        relevance: '',
        coherence: '',
        uncertainty: '',
        historical_contextualisation: '',
        feedback_text: '',
        faults: {
          hallucination: false,
          harmful_handling: false
        },
        faultRationale: '',
        scaleComments: {
          corpus_fidelity: '',
          citation_quality: '',
          relevance: '',
          coherence: '',
          uncertainty: '',
          historical_contextualisation: ''
        }
      }
      
      // Reset submission state
      isSubmitting.value = false
      
      // Reset modal states
      selectedCitation.value = null
      showAllCitations.value = false
      hoveredCitation.value = null
    }, { immediate: false })

    return {
      feedback,
      isSubmitting,
      isFormValid,
      isCommentRequired,
      isFaultRationaleRequired,
      formatDate,
      submitFeedback,
      renderMarkdown,
      getCitationLabel,
      getCitationText,
      getCitationContent,
      selectedCitation,
      showAllCitations,
      hoveredCitation,
      citationCardStyle,
      citationCardReady,
      showCitationCard,
      scheduleHideCitationCard,
      hideCitationCard,
      showCitationModal,
      showAllCitationsModal,
      selectedCitationNumber,
      onCitationRefClick,
      displayCitations
    }
  }
}
</script>

<style scoped>
.inter-rater-playback {
  max-width: 1000px;
  margin: 0 auto;
  padding: 0 1rem;
}

.session-header {
  margin-bottom: 2rem;
  padding: 1.5rem;
  background-color: #f8f9fa;
  border-radius: 8px;
  border-left: 4px solid #6c757d;
}

.conversation-container {
  margin-bottom: 2rem;
}

/* Question and Answer Sections - Chat Interface Style */
.question-section,
.answer-section,
.original-feedback-section {
  margin-bottom: 1.5rem;
}

.message-style-container {
  background: white;
  border-radius: 8px;
  border: 1px solid #e9ecef;
  width: 100%;
  overflow: hidden;
}

.section-header {
  background: #f8f9fa;
  padding: 1rem 1.5rem;
  border-bottom: 1px solid #e9ecef;
}

.section-title {
  color: #111;
  font-size: 1.3rem;
  font-weight: 600;
  margin: 0;
  display: flex;
  align-items: center;
  text-align: left;
}

.section-content {
  background: white;
  padding: 1.5rem;
}

.content-text {
  color: #111;
  font-size: 1rem;
  line-height: 1.6;
}

.content-text .content {
  color: #111 !important;
}

/* Markdown styling for rendered content */
.content :deep(h1),
.content :deep(h2),
.content :deep(h3),
.content :deep(h4),
.content :deep(h5),
.content :deep(h6) {
  color: #111;
  font-weight: 600;
  margin-top: 1.5rem;
  margin-bottom: 0.5rem;
}

.content :deep(h1) { font-size: 1.5rem; }
.content :deep(h2) { font-size: 1.3rem; }
.content :deep(h3) { font-size: 1.1rem; }
.content :deep(h4) { font-size: 1rem; }

.content :deep(p) {
  margin-bottom: 1rem;
  color: #111;
  line-height: 1.6;
}

.content :deep(ul),
.content :deep(ol) {
  margin-bottom: 1rem;
  padding-left: 1.5rem;
  color: #111;
}

.content :deep(li) {
  margin-bottom: 0.25rem;
  color: #111;
}

.content :deep(strong) {
  font-weight: 600;
  color: #111;
}

.content :deep(em) {
  font-style: italic;
  color: #111;
}

.content :deep(blockquote) {
  border-left: 3px solid #ddd;
  padding-left: 1rem;
  margin: 1rem 0;
  color: #666;
  font-style: italic;
}

.content :deep(code) {
  background-color: #f5f5f5;
  padding: 0.2em 0.4em;
  border-radius: 3px;
  font-size: 0.9em;
  color: #111;
}

.content :deep(pre) {
  background-color: #f5f5f5;
  padding: 1em;
  border-radius: 4px;
  overflow-x: auto;
  margin: 1rem 0;
}

.content :deep(pre code) {
  background-color: transparent;
  padding: 0;
  font-size: 0.9em;
  color: #111;
}

.citations-title {
  color: #111;
  font-size: 0.9rem;
  font-weight: 600;
  margin-bottom: 0.5rem;
  display: flex;
  align-items: center;
}

.citations-section {
  background-color: transparent;
  border-radius: 6px;
  padding: 0;
  margin-top: 1rem;
}

/* Citation List Styling (matching ChatHistory.vue) */
.citation-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.citation-item {
  position: relative;
  padding: 0.25rem 0;
  font-family: 'Times New Roman', Times, serif;
  font-size: 0.9rem;
  display: inline-block;
  vertical-align: top;
}

/* In-text [n] references inside the rendered answer (v-html, so :deep) */
.content :deep(a.cite-ref) {
  font-size: 0.78em;
  vertical-align: super;
  line-height: 0;
  text-decoration: none;
  color: #1a5276;
  margin-left: 1px;
  cursor: pointer;
}
.content :deep(a.cite-ref:hover) {
  text-decoration: underline;
}
.citation-number {
  font-variant-numeric: tabular-nums;
  color: #1a5276;
  margin-right: 0.15em;
}

.citation-link {
  text-decoration: underline;
  color: #111;
  cursor: pointer;
  font-family: 'Times New Roman', Times, serif;
  font-size: 0.9rem;
}

.citation-link:hover {
  color: #666;
  text-decoration: underline;
}

.view-all-link {
  text-decoration: underline;
  color: #111;
  cursor: pointer;
  font-family: 'Times New Roman', Times, serif;
  font-size: 0.9rem;
  margin-left: 0.5rem;
}

.view-all-link:hover {
  color: #666;
  text-decoration: underline;
}

/* Citation Tooltip */
.citation-tooltip {
  position: fixed;
  z-index: 1000;
  min-width: 300px;
  max-width: min(400px, calc(100vw - 16px));
  max-height: calc(100vh - 16px);
  overflow-y: auto;
  /* Hidden until measured so it never paints at the wrong place first. */
  opacity: 0;
  pointer-events: none;
}

.citation-tooltip.is-ready {
  opacity: 1;
  pointer-events: auto;
}

.citation-tooltip-content {
  background: white;
  border: 1px solid #dee2e6;
  border-radius: 6px;
  padding: 1rem;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
}

.citation-quote {
  font-style: italic;
  color: #495057;
  margin-bottom: 0.75rem;
  padding: 0.5rem;
  background-color: #f8f9fa;
  border-radius: 4px;
  border-left: 3px solid #6c757d;
}

.citation-meta p {
  margin-bottom: 0.25rem;
  font-size: 0.875rem;
}

.citation-url a {
  color: #495057;
  text-decoration: underline;
}

.citation-url a:hover {
  color: #212529;
}

/* Modal Styling */
.citation-details {
  max-width: 100%;
}

.citation-text,
.citation-full {
  white-space: pre-wrap;
}

.citation-text {
  font-style: italic;
  color: #495057;
  margin-bottom: 1.5rem;
  padding: 1rem;
  background-color: #f8f9fa;
  border-radius: 6px;
  border-left: 4px solid #6c757d;
  line-height: 1.6;
}

.citation-metadata {
  margin-bottom: 1.5rem;
}

.metadata-item {
  margin-bottom: 0.75rem;
  padding: 0.5rem 0;
  border-bottom: 1px solid #f1f3f4;
}

.metadata-item:last-child {
  border-bottom: none;
}

.citation-actions {
  text-align: center;
}

/* All Citations Modal */
.all-citations-list {
  max-height: 60vh;
  overflow-y: auto;
}

.citation-card {
  border: 1px solid #dee2e6;
  border-radius: 8px;
  padding: 1rem;
  margin-bottom: 1rem;
  background-color: white;
}

.citation-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.75rem;
  padding-bottom: 0.5rem;
  border-bottom: 1px solid #f1f3f4;
}

.citation-title {
  font-weight: 600;
  color: #495057;
  margin: 0;
}

.citation-index {
  background-color: #6c757d;
  color: white;
  padding: 0.25rem 0.5rem;
  border-radius: 12px;
  font-size: 0.75rem;
  font-weight: 600;
}

.citation-card .citation-content {
  margin-bottom: 0.75rem;
}

.citation-card .citation-content p {
  font-style: italic;
  color: #495057;
  line-height: 1.5;
  margin: 0;
}

.citation-card .citation-metadata p {
  margin-bottom: 0.25rem;
  font-size: 0.875rem;
}

.citation-card .citation-metadata a {
  color: #495057;
  text-decoration: none;
}

.citation-card .citation-metadata a:hover {
  text-decoration: underline;
}

/* Original Feedback Metrics */
.feedback-metric {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-bottom: 0.5rem;
}

.metric-label {
  font-weight: 600;
  min-width: 120px;
}

.metric-value {
  font-weight: bold;
  color: #495057;
}

.metric-stars {
  display: flex;
  gap: 2px;
}

.star {
  font-size: 1rem;
}

.star.filled {
  color: #6c757d;
}

.star.empty {
  color: #ddd;
}

/* Inter-rater Feedback Form - Chat Interface Style */
.inter-rater-feedback-section {
  margin-top: 3rem;
}

.feedback-container {
  background: white;
  border: 2px solid #e9ecef;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  padding: 0;
}

.feedback-header {
  margin-bottom: 1.5rem;
  text-align: center;
  padding: 1.5rem 1.5rem 0 1.5rem;
}

.feedback-header h4 {
  margin: 0 0 0.5rem 0;
  color: #495057;
  font-size: 18px;
}

.feedback-header .subtitle {
  margin: 0;
  color: #6c757d;
  font-size: 14px;
  line-height: 1.4;
}

.feedback-content {
  padding: 0 1.5rem 1.5rem 1.5rem;
}

/* Likert Scale Styling (matching ExtendedFeedback.vue) */
.rating-sections {
  margin-bottom: 2rem;
}

.feedback-section {
  margin-bottom: 1.5rem;
}

.section-label {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  font-weight: 600;
  color: #495057;
  margin-bottom: 0.75rem;
  font-size: 14px;
}

.likert-scale {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.25rem;
  max-width: 420px;
  margin: 0 auto;
}

.likert-endpoint {
  font-size: 11px;
  color: #6c757d;
  white-space: nowrap;
  flex-shrink: 0;
}

.likert-option {
  display: flex;
  flex-direction: column;
  align-items: center;
  cursor: pointer;
}

.likert-option input[type="radio"] {
  display: none;
}

.likert-label {
  display: flex;
  flex-direction: column;
  align-items: center;
  cursor: pointer;
  padding: 0.25rem;
}

.likert-circle {
  width: 20px;
  height: 20px;
  border: 2px solid #dee2e6;
  border-radius: 50%;
  background-color: white;
  transition: all 0.2s ease;
  margin-bottom: 0.25rem;
}

.likert-circle.active {
  background-color: #363636;
  border-color: #363636;
}

.likert-text {
  font-size: 12px;
  color: #6c757d;
}

.scale-comment {
  margin-top: 0.5rem;
  max-width: 420px;
  margin-left: auto;
  margin-right: auto;
}

.scale-comment .textarea {
  resize: vertical;
  min-height: 50px;
  font-size: 13px;
}

/* Bulma's is-danger help text is #f14668; use the project's error red so no
   pink appears in the rating form regardless of which parent wraps the hint. */
.help.is-danger {
  color: #e74c3c;
}

.scale-comment .help.is-danger {
  font-size: 12px;
  margin-top: 0.25rem;
  color: #e74c3c;
}

/* Action Buttons (matching ExtendedFeedback.vue) */
.feedback-actions {
  display: flex;
  justify-content: flex-end;
  gap: 1rem;
  border-top: 1px solid #e9ecef;
  padding-top: 1rem;
  margin-top: 1.5rem;
}

.cancel-btn {
  background-color: #6c757d;
  color: white;
  border: none;
  border-radius: 4px;
  padding: 0.5rem 1rem;
  cursor: pointer;
  font-size: 14px;
  transition: background-color 0.2s ease;
}

.cancel-btn:hover:not(:disabled) {
  background-color: #545b62;
}

.submit-btn {
  background-color: #28a745;
  color: white;
  border: none;
  border-radius: 4px;
  padding: 0.5rem 1rem;
  cursor: pointer;
  font-size: 14px;
  transition: background-color 0.2s ease;
}

.submit-btn:hover:not(:disabled) {
  background-color: #218838;
}

.submit-btn:disabled,
.cancel-btn:disabled {
  background-color: #6c757d;
  cursor: not-allowed;
  opacity: 0.6;
}

/* Responsive Design */
@media (max-width: 768px) {
  .inter-rater-playback {
    padding: 0 0.5rem;
  }
  
  .session-header {
    padding: 1rem;
  }
  
  .likert-scale {
    max-width: 320px;
  }

  .feedback-actions {
    flex-direction: column;
  }
}

/* Faults Section (matching ExtendedFeedback.vue) */
.faults-section {
  border-top: 1px solid #e9ecef;
  padding-top: 1.5rem;
  margin-top: 1.5rem;
}

.faults-instruction {
  font-size: 14px;
  color: #495057;
  margin-bottom: 0.75rem;
}

.faults-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 1rem;
  margin-bottom: 1rem;
}

.fault-option {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.fault-option input[type="checkbox"] {
  margin: 0;
}

.fault-option label {
  display: flex;
  align-items: center;
  gap: 0.25rem;
  font-size: 14px;
  color: #495057;
  cursor: pointer;
}

.fault-rationale {
  margin-top: 0.75rem;
}

.fault-rationale-label {
  display: block;
  font-size: 13px;
  color: #495057;
  margin-bottom: 0.25rem;
}

.fault-rationale .textarea {
  resize: vertical;
  min-height: 50px;
  font-size: 13px;
}

.fault-rationale .help.is-danger {
  font-size: 12px;
  margin-top: 0.25rem;
  color: #e74c3c;
}

.form-invalid-note {
  color: #e74c3c;
  font-size: 0.9rem;
}

@media (max-width: 768px) {
  .faults-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

/* Visual Improvements */
.card {
  transition: box-shadow 0.3s ease;
}

.card:hover {
  box-shadow: 0 4px 12px rgba(0,0,0,0.1);
}

.notification.is-info.is-light {
  border-left: 4px solid #209cee;
}
</style>
