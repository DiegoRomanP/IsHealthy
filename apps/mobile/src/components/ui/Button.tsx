import { ActivityIndicator, Pressable, StyleSheet, Text, type StyleProp, type ViewStyle } from 'react-native';
import { colors, radius, spacing } from '../../styles/theme';

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger';
type Size = 'sm' | 'md' | 'lg';

interface ButtonProps {
  title: string;
  onPress: () => void;
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  disabled?: boolean;
  style?: StyleProp<ViewStyle>;
}

const variantStyles: Record<Variant, { bg: string; fg: string; border: string }> = {
  primary: { bg: colors.primary, fg: '#ffffff', border: colors.primary },
  secondary: { bg: colors.surface, fg: colors.text, border: colors.border },
  ghost: { bg: 'transparent', fg: colors.primary, border: 'transparent' },
  danger: { bg: colors.badSoft, fg: colors.bad, border: colors.badSoft },
};

const sizeStyles: Record<Size, { height: number; fontSize: number; paddingH: number; radius: number }> = {
  sm: { height: 32, fontSize: 13, paddingH: spacing.md, radius: radius.sm },
  md: { height: 40, fontSize: 15, paddingH: spacing.lg, radius: radius.md },
  lg: { height: 48, fontSize: 16, paddingH: spacing.xl, radius: radius.md },
};

export function Button({
  title,
  onPress,
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled = false,
  style,
}: ButtonProps): JSX.Element {
  const variantStyle = variantStyles[variant];
  const sizeStyle = sizeStyles[size];
  const inactive = disabled || loading;
  return (
    <Pressable
      onPress={onPress}
      disabled={inactive}
      accessibilityRole="button"
      accessibilityLabel={title}
      style={({ pressed }) => [
        styles.base,
        {
          backgroundColor: variantStyle.bg,
          borderColor: variantStyle.border,
          height: sizeStyle.height,
          paddingHorizontal: sizeStyle.paddingH,
          borderRadius: sizeStyle.radius,
          opacity: inactive ? 0.6 : pressed ? 0.85 : 1,
        },
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={variantStyle.fg} size="small" />
      ) : (
        <Text style={[styles.text, { color: variantStyle.fg, fontSize: sizeStyle.fontSize }]}>{title}</Text>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
    flexDirection: 'row',
    gap: spacing.sm,
  },
  text: { fontWeight: '600' },
});
