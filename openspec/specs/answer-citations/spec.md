# answer-citations Specification

## Purpose
Answers cite their retrieved sources in the text, IEEE style, with each `[n]` linked to the matching entry in the numbered citation list, in the chat view and the inter-rater playback.

## Requirements

### Requirement: In-Text Citation Prompt
The system prompt SHALL instruct the model to cite the context documents in the
text, IEEE style, as `[n]` where `n` is the document's number in the context.
Context document numbers SHALL match positions in the citation list sent to the
frontend. The prompt SHALL NOT name a corpus.

#### Scenario: Quotation is cited
- **GIVEN** an answer that quotes a context document
- **WHEN** the model writes the quotation
- **THEN** `[n]` SHALL follow it, naming the quoted document's context number

#### Scenario: No self-written reference list
- **WHEN** the model completes an answer
- **THEN** the answer SHALL NOT contain its own reference list

#### Scenario: Numbers match the citation list
- **GIVEN** documents formatted as `Document 1`..`Document k` for the prompt
- **WHEN** the references event is streamed
- **THEN** citation `i` in the list SHALL be the document labelled `Document i`

### Requirement: Linked In-Text Citations
The chat view and the inter-rater playback SHALL number their citation lists
`[1]`..`[n]` and SHALL render each in-text reference (`[3]`, `[3][7]`,
`[3, 7]`, `[3-5]`) as a link that opens the matching citation. Both views SHALL
use the same linking code.

#### Scenario: Reviewer opens a cited passage
- **GIVEN** a seeded answer containing `[3]` shown in the inter-rater playback
- **WHEN** the reviewer clicks `[3]`
- **THEN** the citation modal SHALL open on the citation listed as `[3]`,
  titled `Citation [3]`

#### Scenario: Number outside the list stays text
- **GIVEN** an answer containing `[25]` and a list of 20 citations
- **WHEN** the answer is rendered
- **THEN** `[25]` SHALL be shown as plain text, not a link

#### Scenario: Code and existing links are untouched
- **GIVEN** an answer with `[2]` inside a code span or an existing link
- **WHEN** the answer is rendered
- **THEN** that `[2]` SHALL NOT be converted

### Requirement: IEEE Display Order
Both views SHALL number citations in order of first appearance in the answer,
then uncited documents in context order, using the same display numbers in
in-text links, the citation list and the citation modals. The stored answer and
citation list SHALL keep context numbering.

#### Scenario: Answer cites a late document first
- **GIVEN** an answer whose references appear in the order `[19]`, `[1]`, `[2]`
  and a list of 20 citations
- **WHEN** the answer is rendered
- **THEN** they SHALL be shown as `[1]`, `[2]`, `[3]`, opening context
  documents 19, 1 and 2
- **AND** the list SHALL show context document 19 first, as `[1]`
- **AND** uncited documents SHALL follow from `[4]`, in context order
