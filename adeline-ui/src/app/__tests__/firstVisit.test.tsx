import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import Home from '../page';
import SampleLesson from '../sample-lesson/page';
import Login from '../login/page';

const navigation = vi.hoisted(() => ({ query: '', push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }));
vi.mock('next/navigation', () => ({
  useSearchParams: () => new URLSearchParams(navigation.query),
  useRouter: () => navigation,
}));

it('provides direct, distinct parent and learner entry links', () => {
  render(<Home />);
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Education as Unique as Your Child');
  expect(screen.getByRole('link', { name: 'Create a family account' })).toHaveAttribute('href', '/login?parent=1&mode=register');
  expect(screen.getByRole('link', { name: 'Parent sign-in' })).toHaveAttribute('href', '/login?parent=1');
  expect(screen.getByRole('link', { name: 'Learner sign-in' })).toHaveAttribute('href', '/login');
  expect(screen.getByRole('link', { name: 'See a sample lesson' })).toHaveAttribute('href', '/sample-lesson');
});

it('opens family registration without presenting the learner PIN', () => {
  navigation.query = 'parent=1&mode=register';
  render(<Login />);
  expect(screen.getByRole('heading', { name: 'Create your family account' })).toBeInTheDocument();
  expect(screen.getByLabelText('Parent email')).toBeInTheDocument();
  expect(screen.queryByLabelText('4-digit PIN')).not.toBeInTheDocument();
});

it('keeps the learner sign-in path distinct', () => {
  navigation.query = 'parent=1';
  render(<Login />);
  fireEvent.click(screen.getByRole('button', { name: 'Back to learner sign in' }));
  expect(screen.getByRole('heading', { name: 'Learner sign-in' })).toBeInTheDocument();
  expect(screen.getByLabelText('4-digit PIN')).toBeInTheDocument();
});

it('gives a complete sample without asking the learner to enter data', () => {
  render(<SampleLesson />);
  const reveal = screen.getByText(/reveal the explanation/i);
  expect(reveal.closest('details')).not.toHaveAttribute('open');
  fireEvent.click(reveal);
  expect(reveal.closest('details')).toHaveAttribute('open');
  expect(screen.getByText(/^sample observation:$/i)).toBeInTheDocument();
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
});
