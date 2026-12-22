using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.Config;
using Vintagestory.API.MathTools;
using Vintagestory.API.Server;

namespace Hansa
{
    /// <summary>Who works at a site, as the work sees them: what they hold and carry, and how things are given and told to them. The self-tests have hands of their own.</summary>
    public interface IYardHand
    {
        string Name { get; }
        Vec3d At { get; }
        /// <summary>Creative: what is put in is not taken from them.</summary>
        bool Free { get; }
        ItemSlot Held { get; }
        ItemSlot OffHand { get; }
        IEnumerable<ItemSlot> Bags { get; }
        /// <summary>Into their bags, and what does not fit at their feet.</summary>
        void Give(ItemStack stack);
        void Tell(string code, params object[] args);
    }

    public class PlayerHand : IYardHand
    {
        readonly IServerPlayer player;

        public PlayerHand(IServerPlayer player) => this.player = player;

        public string Name => player.PlayerName;
        public Vec3d At => player.Entity.Pos.XYZ;
        public bool Free => player.WorldData.CurrentGameMode == EnumGameMode.Creative;
        public ItemSlot Held => player.InventoryManager.ActiveHotbarSlot;
        public ItemSlot OffHand => player.InventoryManager.OffhandHotbarSlot;

        public IEnumerable<ItemSlot> Bags =>
            new[] { Held }.Concat(player.InventoryManager.GetHotbarInventory()).Concat(player.InventoryManager.GetOwnInventory("backpack"))
                .Where(s => s is { Empty: false }).Distinct();

        public void Give(ItemStack stack)
        {
            if (!player.InventoryManager.TryGiveItemstack(stack, true)) player.Entity.World.SpawnItemEntity(stack, At.Add(0, 0.3, 0));
        }

        public void Tell(string code, params object[] args) => player.SendIngameError("ships-site", Lang.GetL(player.LanguageCode, code, args));
    }
}
