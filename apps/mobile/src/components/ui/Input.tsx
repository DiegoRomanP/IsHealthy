import { StyleSheet, Text, TextInput, View, type TextInputProps } from 'react-native';
import { colors, radius, spacing } from '../../styles/theme';

/**
 * Input con label y error — espejo del Input del web. El error se anuncia con
 * accessibilityRole="alert" (RN no tiene el atributo role del DOM).
 */

interface InputProps extends TextInputProps {
  label: string;
  error?: string;
}

export function Input({ label, error, ...textInputProps }: InputProps): JSX.Element {
  return (
    <View style={styles.wrapper}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        style={[styles.input, error !== undefined && styles.inputError]}
        placeholderTextColor={colors.textMuted}
        accessibilityLabel={label}
        {...textInputProps}
      />
      {error !== undefined && error !== '' ? (
        <Text style={styles.error} accessibilityRole="alert">
          {error}
        </Text>
      ) : null}
    </View>
  );
}

interface TextareaProps extends TextInputProps {
  label: string;
  error?: string;
}

export function Textarea({ label, error, ...textInputProps }: TextareaProps): JSX.Element {
  return (
    <View style={styles.wrapper}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        style={[styles.input, styles.textarea, error !== undefined && styles.inputError]}
        placeholderTextColor={colors.textMuted}
        multiline
        accessibilityLabel={label}
        {...textInputProps}
      />
      {error !== undefined && error !== '' ? (
        <Text style={styles.error} accessibilityRole="alert">
          {error}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrapper: { gap: 6 },
  label: { fontSize: 14, fontWeight: '600', color: colors.text },
  input: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    backgroundColor: colors.surface,
    color: colors.text,
    fontSize: 15,
    paddingHorizontal: spacing.md,
    paddingVertical: 10,
  },
  inputError: { borderColor: colors.bad },
  textarea: { minHeight: 96, textAlignVertical: 'top' },
  error: { fontSize: 13, color: colors.bad },
});
