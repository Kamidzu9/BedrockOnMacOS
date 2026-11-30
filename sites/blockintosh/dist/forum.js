'use strict';

const repository = 'multision/blockintosh-releases';
const topicsEndpoint = `https://api.github.com/repos/${repository}/issues?state=all&per_page=50&sort=updated&direction=desc`;
const issueURL = `https://github.com/${repository}/issues`;
const topicList = document.querySelector('#forum-topic-list');
const summary = document.querySelector('#forum-summary');
const searchInput = document.querySelector('#forum-search');
const categoryFilter = document.querySelector('#forum-category');
const stateFilter = document.querySelector('#forum-state');
const composeForm = document.querySelector('#forum-compose-form');
let topics = [];

function node(tag, text, className) {
  const result = document.createElement(tag);
  if (text) result.textContent = text;
  if (className) result.className = className;
  return result;
}

function categoryFor(issue) {
  const knownCategories = ['Question', 'Help', 'Bug report', 'Idea', 'Showcase', 'Community'];
  const title = issue.title || '';
  const match = title.match(/^\s*(?:\[([^\]]+)\]|([^:]{2,24}):)\s*/);
  const prefix = match?.[1] || match?.[2];
  if (prefix) {
    const category = knownCategories.find(value => value.toLowerCase() === prefix.trim().toLowerCase());
    if (category) return category;
  }
  const label = Array.isArray(issue.labels)
    ? issue.labels.map(item => typeof item === 'string' ? item : item.name).find(Boolean)
    : '';
  return knownCategories.find(value => value.toLowerCase() === String(label).toLowerCase()) || 'Community';
}

function safeIssueURL(value) {
  try {
    const url = new URL(value);
    if (url.protocol === 'https:' && url.hostname === 'github.com' &&
        url.pathname.startsWith(`/${repository}/issues/`)) return url.href;
  } catch { }
  return null;
}

function excerpt(value) {
  return String(value || '')
    .replace(/```[\s\S]*?```/g, ' Code sample ')
    .replace(/!\[[^\]]*\]\([^)]*\)/g, ' Image attachment ')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/[`*_>#]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 220);
}

function updatedLabel(value) {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return 'Updated recently';
  return `Updated ${date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })}`;
}

function renderTopics() {
  const query = searchInput.value.trim().toLowerCase();
  const category = categoryFilter.value;
  const state = stateFilter.value;
  const filtered = topics.filter(issue => {
    const issueCategory = categoryFor(issue);
    const matchesCategory = category === 'all' || issueCategory === category;
    const matchesState = state === 'all' || issue.state === state;
    const searchable = `${issue.title} ${issue.body || ''} ${issue.user?.login || ''}`.toLowerCase();
    return matchesCategory && matchesState && searchable.includes(query);
  });

  topicList.replaceChildren();
  summary.textContent = `${filtered.length} ${filtered.length === 1 ? 'topic' : 'topics'} · updated from GitHub`;
  if (!filtered.length) {
    const empty = node('li', '', 'forum-message');
    empty.append(node('h3', topics.length ? 'No topics match those filters.' : 'No topics yet.'));
    empty.append(node('p', topics.length
      ? 'Try another search or category.'
      : 'Be the first to start a conversation with the community.'));
    topicList.append(empty);
    topicList.setAttribute('aria-busy', 'false');
    return;
  }

  for (const issue of filtered) {
    const destination = safeIssueURL(issue.html_url);
    if (!destination) continue;

    const item = node('li', '', 'forum-topic');
    const main = node('div', '', 'forum-topic-main');
    const header = node('div', '', 'forum-topic-heading');
    const link = node('a', issue.title || 'Untitled topic');
    link.href = destination;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    header.append(link, node('span', categoryFor(issue), 'forum-topic-category'));
    main.append(header);

    const description = excerpt(issue.body);
    if (description) main.append(node('p', description, 'forum-topic-excerpt'));

    const metadata = node('div', '', 'forum-topic-meta');
    const author = issue.user?.login || 'GitHub user';
    metadata.append(
      node('span', `#${issue.number} · ${author}`),
      node('span', updatedLabel(issue.updated_at)),
      node('span', `${issue.comments || 0} ${issue.comments === 1 ? 'reply' : 'replies'}`),
    );
    main.append(metadata);

    const status = node('span', issue.state === 'open' ? 'Open' : 'Closed',
      `forum-topic-state${issue.state === 'open' ? ' is-open' : ''}`);
    item.append(main, status);
    topicList.append(item);
  }
  topicList.setAttribute('aria-busy', 'false');
}

async function loadTopics() {
  try {
    const response = await fetch(topicsEndpoint, {
      headers: { Accept: 'application/vnd.github+json' },
      signal: AbortSignal.timeout(10000),
    });
    if (!response.ok) throw new Error(`GitHub returned HTTP ${response.status}`);
    const data = await response.json();
    if (!Array.isArray(data)) throw new Error('GitHub returned an invalid topic list');
    topics = data.filter(issue => issue && !issue.pull_request && Number.isInteger(issue.number));
    renderTopics();
  } catch (error) {
    topicList.replaceChildren();
    const message = node('li', '', 'forum-message');
    message.append(node('h3', 'Topics are temporarily unavailable.'));
    message.append(node('p', 'GitHub could not be reached. You can still browse or post directly on the issue board.'));
    const link = node('a', 'Open the GitHub topic board ↗');
    link.href = issueURL;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    message.append(link);
    topicList.append(message);
    topicList.setAttribute('aria-busy', 'false');
    summary.textContent = 'Could not load topics';
  }
}

for (const control of [searchInput, categoryFilter, stateFilter]) {
  control.addEventListener('input', renderTopics);
  control.addEventListener('change', renderTopics);
}

composeForm.addEventListener('submit', event => {
  event.preventDefault();
  const category = document.querySelector('#forum-compose-category').value.trim();
  const title = document.querySelector('#forum-compose-title').value.trim();
  const body = document.querySelector('#forum-compose-body').value.trim();
  if (!category || !title || !body) return;

  const destination = new URL(`${issueURL}/new`);
  destination.searchParams.set('title', `${category}: ${title}`);
  destination.searchParams.set('body', `${body}\n\n---\nPosted from the Blockintosh community forum.`);
  window.location.assign(destination.href);
});

loadTopics();
