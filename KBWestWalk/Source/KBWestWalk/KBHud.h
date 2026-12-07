#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"

class AKBPlayerController;

// Whole on-screen UI, built in code (no UMG assets needed).
class SKBHud : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SKBHud) {}
		SLATE_ARGUMENT(TWeakObjectPtr<AKBPlayerController>, Owner)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

private:
	TWeakObjectPtr<AKBPlayerController> Owner;

	TSharedRef<SWidget> MakeButton(const FText& Label, TFunction<void()> OnClick, TFunction<bool()> IsActive);
	TSharedRef<SWidget> MakeLegendRow(const FLinearColor& Color, const FText& Label, const FString& Status);
	TSharedRef<SWidget> MakeInfoPanel();
	TSharedRef<SWidget> MakeBottomBar();
	TSharedRef<SWidget> MakeNavRail();
	TSharedRef<SWidget> MakeSection(const FText& Title);
	TSharedRef<SWidget> MakeNavButton(const FText& Label, const FText& Sub, TFunction<void()> OnClick, TFunction<bool()> IsActive);
};
