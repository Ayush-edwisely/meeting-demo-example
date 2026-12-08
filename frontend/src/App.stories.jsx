import { ChakraProvider } from '@chakra-ui/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { expect, screen, waitFor } from 'storybook/test';
import preview from '../.storybook/preview';
import App from './App.jsx';

const SEED = [
  { id: 1, title: 'Write pytest unit tests for grading module', description: 'Parametrize score boundaries', completed: true },
  { id: 2, title: 'Storybook stories for TodoItem', description: 'Mobile, tablet, laptop and wide viewports', completed: false },
  { id: 3, title: 'Playwright E2E on Chromium, Firefox and WebKit', description: '', completed: false },
];

// ponytail: in-memory fake of the /api/todos backend so stories run without a server.
const fakeApi = (initial, { fail = false } = {}) => {
  let todos = structuredClone(initial);
  const json = (data, status = 200) =>
    new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });

  return async (url, opts = {}) => {
    const { pathname } = new URL(url, window.location.href);
    const method = opts.method ?? 'GET';
    const body = opts.body ? JSON.parse(opts.body) : {};
    const id = Number(pathname.split('/')[3]);
    const todo = todos.find((t) => t.id === id);

    if (fail) return json({ detail: 'Server error' }, 500);
    if (method === 'GET') return json(todos);
    if (method === 'POST' && pathname.endsWith('/toggle')) return json(Object.assign(todo, { completed: !todo.completed }));
    if (method === 'POST' && todos.some((t) => t.title === body.title)) {
      return json({ detail: `Todo with title '${body.title}' already exists` }, 409);
    }
    if (method === 'POST') {
      const created = { id: Math.max(0, ...todos.map((t) => t.id)) + 1, title: body.title, description: body.description ?? '', completed: false };
      todos.push(created);
      return json(created, 201);
    }
    if (method === 'PUT') return json(Object.assign(todo, body));
    if (method === 'DELETE') {
      todos = todos.filter((t) => t.id !== id);
      return json({ message: `Todo with id '${id}' deleted` });
    }
  };
};

// Toasts are checked by a11y and screenshots too: wait until the toast and its parents are fully shown.
const settled = (el) => !el || (getComputedStyle(el).opacity === '1' && settled(el.parentElement));
const waitForToast = (text) => waitFor(() => expect(settled(screen.getByText(text))).toBe(true));

const meta = preview.meta({
  title: 'App/Todo List',
  component: App,
  parameters: { layout: 'fullscreen' },
  args: { todos: SEED, fail: false },
  // Swap fetch for the fake API before each story; restore afterwards.
  beforeEach: ({ args }) => {
    const realFetch = window.fetch;
    const api = fakeApi(args.todos, { fail: args.fail });
    window.fetch = (url, opts) => (String(url).includes('/api/todos') ? api(url, opts) : realFetch(url, opts));
    return () => {
      window.fetch = realFetch;
    };
  },
  decorators: [
    (Story) => (
      <ChakraProvider>
        <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
          <Story />
        </QueryClientProvider>
      </ChakraProvider>
    ),
  ],
  render: () => <App />,
});

export const Seeded = meta.story({
  play: async ({ canvas }) => {
    await waitFor(() => expect(canvas.getByText(SEED[0].title)).toBeVisible());
    await expect(canvas.getByText('2 pending')).toBeVisible();
    await expect(canvas.getByText('1 done')).toBeVisible();
  },
});

export const Empty = meta.story({
  args: { todos: [] },
  play: async ({ canvas }) => {
    await expect(await canvas.findByText('No todos yet')).toBeVisible();
  },
});

export const LoadError = meta.story({
  args: { fail: true },
  play: async ({ canvas }) => {
    await expect(await canvas.findByText(/Failed to load todos/)).toBeVisible();
  },
});

export const AddTodo = meta.story({
  args: { todos: [] },
  play: async ({ canvas, userEvent }) => {
    const add = canvas.getByTestId('create-todo-btn');
    await expect(add).toBeDisabled();

    await userEvent.type(canvas.getByTestId('todo-title-input'), 'Ship the CI pipeline');
    await userEvent.type(canvas.getByTestId('todo-description-input'), 'Green on every PR');
    await userEvent.click(add);

    await waitFor(() => expect(canvas.getByText('Ship the CI pipeline')).toBeVisible());
    await expect(canvas.getByText('1 pending')).toBeVisible();
    await expect(canvas.getByTestId('todo-title-input')).toHaveValue('');

    await waitForToast('Todo created');
  },
});

export const DuplicateTitle = meta.story({
  play: async ({ canvas, userEvent }) => {
    await canvas.findByText(SEED[1].title);
    await userEvent.type(canvas.getByTestId('todo-title-input'), SEED[1].title);
    await userEvent.click(canvas.getByTestId('create-todo-btn'));

    // The API answers 409 and the user sees why; the list is unchanged.
    await waitForToast(/already exists/);
    await expect(canvas.getAllByText(SEED[1].title)).toHaveLength(1);
  },
});

export const ToggleEditDelete = meta.story({
  play: async ({ canvas, userEvent }) => {
    await canvas.findByText(SEED[1].title);

    await userEvent.click(canvas.getByTestId('toggle-2'));
    await waitFor(() => expect(canvas.getByText('2 done')).toBeVisible());

    await userEvent.click(canvas.getByTestId('edit-3'));
    const title = canvas.getByTestId('edit-title-3');
    await userEvent.clear(title);
    await userEvent.type(title, 'E2E on every browser');
    await userEvent.click(canvas.getByTestId('save-edit-3'));
    await waitFor(() => expect(canvas.getByText('E2E on every browser')).toBeVisible());

    await userEvent.click(canvas.getByTestId('delete-1'));
    await waitFor(() => expect(canvas.queryByText(SEED[0].title)).toBeNull());
  },
});

// Same seeded screen at each breakpoint from the deck; fails if the page scrolls sideways.
const noHorizontalScroll = async ({ canvas, canvasElement }) => {
  await canvas.findByText(SEED[0].title);
  const doc = canvasElement.ownerDocument.documentElement;
  await expect(doc.scrollWidth).toBeLessThanOrEqual(doc.clientWidth);
};

export const Mobile = meta.story({ globals: { viewport: { value: 'mobile' } }, play: noHorizontalScroll });
export const Tablet = meta.story({ globals: { viewport: { value: 'tablet' } }, play: noHorizontalScroll });
export const Laptop = meta.story({ globals: { viewport: { value: 'laptop' } }, play: noHorizontalScroll });
export const Wide = meta.story({ globals: { viewport: { value: 'wide' } }, play: noHorizontalScroll });
