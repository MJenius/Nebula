import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import AuthModal from '@/components/AuthModal';

const login = jest.fn();
const register = jest.fn();
const mergeGuestData = jest.fn();
const authState = { login, register, diaryEntries: [] };

jest.mock('@/store/useAppStore', () => ({
  useAppStore: (selector) => selector(authState),
}));
jest.mock('@/lib/api/guest', () => ({
  mergeGuestData: (...args) => mergeGuestData(...args),
}));
jest.mock('@/lib/api/client', () => ({
  userMessage: (error, fallback) => error?.message || fallback,
}));

beforeEach(() => {
  login.mockReset();
  register.mockReset();
  mergeGuestData.mockReset().mockResolvedValue({ watchlistFailed: 0, diaryPreserved: 0 });
  authState.diaryEntries = [];
});

test('successful login disables submission while pending and closes after completion', async () => {
  let resolveLogin;
  login.mockReturnValue(new Promise((resolve) => { resolveLogin = resolve; }));
  const onClose = jest.fn();
  render(<AuthModal isOpen onClose={onClose} />);

  fireEvent.change(screen.getByPlaceholderText('Email Address'), { target: { value: 'user@example.com' } });
  fireEvent.change(screen.getByPlaceholderText('Password'), { target: { value: 'a secure password' } });
  const submit = screen.getByRole('button', { name: 'Sign In' });
  fireEvent.click(submit);

  expect(submit).toBeDisabled();
  resolveLogin({ id: '1' });
  await waitFor(() => expect(onClose).toHaveBeenCalled());
});

test('registration succeeds then asks the user to sign in', async () => {
  register.mockResolvedValue({ id: '1' });
  render(<AuthModal isOpen onClose={jest.fn()} />);
  fireEvent.click(screen.getByRole('button', { name: 'Join now' }));
  fireEvent.change(screen.getByPlaceholderText('Username'), { target: { value: 'new_user' } });
  fireEvent.change(screen.getByPlaceholderText('Email Address'), { target: { value: 'new@example.com' } });
  fireEvent.change(screen.getByPlaceholderText('Password'), { target: { value: 'a secure password' } });
  fireEvent.click(screen.getByRole('button', { name: 'Create Account' }));

  expect(await screen.findByText('Account created. Sign in with your new credentials.')).toBeInTheDocument();
  expect(register).toHaveBeenCalledWith({ email: 'new@example.com', username: 'new_user', password: 'a secure password' });
});

test('registration conflict is presented safely', async () => {
  register.mockRejectedValue(new Error('Username is already registered'));
  render(<AuthModal isOpen onClose={jest.fn()} />);
  fireEvent.click(screen.getByRole('button', { name: 'Join now' }));
  fireEvent.change(screen.getByPlaceholderText('Username'), { target: { value: 'taken' } });
  fireEvent.change(screen.getByPlaceholderText('Email Address'), { target: { value: 'new@example.com' } });
  fireEvent.change(screen.getByPlaceholderText('Password'), { target: { value: 'a secure password' } });
  fireEvent.click(screen.getByRole('button', { name: 'Create Account' }));

  expect(await screen.findByText('Username is already registered')).toBeInTheDocument();
});

test('invalid credentials are shown without closing the modal', async () => {
  login.mockRejectedValue(new Error('Invalid authentication credentials'));
  const onClose = jest.fn();
  render(<AuthModal isOpen onClose={onClose} />);
  fireEvent.change(screen.getByPlaceholderText('Email Address'), { target: { value: 'user@example.com' } });
  fireEvent.change(screen.getByPlaceholderText('Password'), { target: { value: 'wrong' } });
  fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));
  expect(await screen.findByText('Invalid authentication credentials')).toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
});

test('duplicate email registration is presented safely', async () => {
  register.mockRejectedValue(new Error('Email is already registered'));
  render(<AuthModal isOpen onClose={jest.fn()} />);
  fireEvent.click(screen.getByRole('button', { name: 'Join now' }));
  fireEvent.change(screen.getByPlaceholderText('Username'), { target: { value: 'new_user' } });
  fireEvent.change(screen.getByPlaceholderText('Email Address'), { target: { value: 'used@example.com' } });
  fireEvent.change(screen.getByPlaceholderText('Password'), { target: { value: 'a secure password' } });
  fireEvent.click(screen.getByRole('button', { name: 'Create Account' }));
  expect(await screen.findByText('Email is already registered')).toBeInTheDocument();
});
